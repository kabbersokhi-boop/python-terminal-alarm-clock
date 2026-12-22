"""Deterministic tests for alarm parsing, scheduling, and waiting."""

import calendar
import io
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

import alarm


def utc_timestamp(year, month, day, hour, minute, second=0):
    return calendar.timegm((year, month, day, hour, minute, second))


def next_utc_alarm(value, now):
    return alarm.next_clock_alarm(value, now, localtime=time.gmtime, mktime=calendar.timegm)


class ParsingTests(unittest.TestCase):
    def test_clock_time(self):
        self.assertEqual(alarm.parse_clock_time("07:30"), (7, 30))
        for value in ("7:30", "24:00", "12:60", "noon", "07:30:00"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                alarm.parse_clock_time(value)

    def test_duration(self):
        self.assertEqual(alarm.parse_duration("30s"), 30)
        self.assertEqual(alarm.parse_duration("10m"), 600)
        self.assertEqual(alarm.parse_duration("2h"), 7200)
        self.assertEqual(alarm.parse_duration("8760h"), alarm.MAX_DURATION_SECONDS)
        for value in ("0s", "-1m", "1d", "1.5h", "01m", "8761h", "9" * 5000 + "h"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                alarm.parse_duration(value)


class SchedulingTests(unittest.TestCase):
    def test_future_today(self):
        now = utc_timestamp(2026, 12, 22, 7, 29, 59)
        self.assertEqual(next_utc_alarm("07:30", now), utc_timestamp(2026, 12, 22, 7, 30))

    def test_same_minute_and_exact_match_mean_tomorrow(self):
        tomorrow = utc_timestamp(2026, 12, 23, 7, 30)
        for second in (0, 1, 59):
            with self.subTest(second=second):
                now = utc_timestamp(2026, 12, 22, 7, 30, second)
                self.assertEqual(next_utc_alarm("07:30", now), tomorrow)

    def test_past_time_rolls_over_midnight(self):
        now = utc_timestamp(2026, 12, 22, 23, 59)
        self.assertEqual(next_utc_alarm("00:01", now), utc_timestamp(2026, 12, 23, 0, 1))

    def test_nonexistent_local_time_is_rejected(self):
        def normalized_mktime(parts):
            # Model a spring-forward gap that normalizes 02:30 to 03:30.
            if parts[3:5] == (2, 30):
                return calendar.timegm((parts[0], parts[1], parts[2], 3, 30, 0))
            return calendar.timegm(parts)

        now = utc_timestamp(2026, 3, 8, 1, 0)
        with self.assertRaisesRegex(ValueError, "does not exist"):
            alarm.next_clock_alarm("02:30", now, localtime=time.gmtime,
                                   mktime=normalized_mktime)

    @unittest.skipUnless(hasattr(time, "tzset"), "requires POSIX local time")
    def test_dst_fold_uses_next_occurrence_and_past_gap_uses_tomorrow(self):
        original_tz = os.environ.get("TZ")
        try:
            os.environ["TZ"] = "America/New_York"
            time.tzset()
            if time.tzname != ("EST", "EDT"):
                self.skipTest("America/New_York timezone data unavailable")

            first_0145 = time.mktime((2026, 11, 1, 1, 45, 0, 0, 0, 1))
            second_0130 = time.mktime((2026, 11, 1, 1, 30, 0, 0, 0, 0))
            self.assertEqual(alarm.next_clock_alarm("01:30", first_0145), second_0130)
            first_0130 = time.mktime((2026, 11, 1, 1, 30, 0, 0, 0, 1))
            next_day_0130 = time.mktime((2026, 11, 2, 1, 30, 0, 0, 0, -1))
            self.assertEqual(alarm.next_clock_alarm("01:30", first_0130), next_day_0130)

            after_gap = time.mktime((2026, 3, 8, 4, 0, 0, 0, 0, -1))
            next_day = time.mktime((2026, 3, 9, 2, 30, 0, 0, 0, -1))
            self.assertEqual(alarm.next_clock_alarm("02:30", after_gap), next_day)
        finally:
            if original_tz is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = original_tz
            time.tzset()


class WaitingTests(unittest.TestCase):
    def test_waits_without_early_alert(self):
        now = 100.0
        sleeps = []

        def clock():
            return now

        def sleep(seconds):
            nonlocal now
            self.assertGreater(seconds, 0)
            self.assertLessEqual(seconds, 1)
            sleeps.append(seconds)
            now += seconds

        alarm.wait_until(102.5, clock=clock, sleep=sleep)
        self.assertEqual(sleeps, [1, 1, 0.5])
        self.assertEqual(now, 102.5)

    def test_wall_alarm_rechecks_after_clock_change(self):
        wall = 100.0
        sleeps = []

        def sleep(seconds):
            nonlocal wall
            sleeps.append(seconds)
            wall += seconds
            if len(sleeps) == 1:
                wall -= 2

        alarm.wait_until(102.0, clock=lambda: wall, sleep=sleep)
        self.assertEqual(wall, 102.0)
        self.assertEqual(len(sleeps), 4)

    def test_forward_wall_jump_finishes_without_an_early_alert(self):
        wall = 100.0
        sleeps = []

        def sleep(seconds):
            nonlocal wall
            sleeps.append(seconds)
            wall += seconds + 10

        alarm.wait_until(105.0, clock=lambda: wall, sleep=sleep)
        self.assertEqual(sleeps, [1.0])
        self.assertGreaterEqual(wall, 105.0)

    def test_visible_alert_without_terminal_sound(self):
        output = io.StringIO()
        alarm.ring("Leave for train", output=output, sleep=lambda _: None)
        self.assertIn("ALARM! Leave for train", output.getvalue())
        self.assertNotIn("\a", output.getvalue())

    def test_terminal_alert_emits_three_bells_once(self):
        class Terminal(io.StringIO):
            def isatty(self):
                return True

        output = Terminal()
        sleeps = []
        alarm.ring("Wake up", output=output, sleep=sleeps.append)
        self.assertEqual(output.getvalue().count("ALARM! Wake up"), 1)
        self.assertEqual(output.getvalue().count("\a"), 3)
        self.assertEqual(sleeps, [1, 1])


class CliTests(unittest.TestCase):
    def test_relative_cli_estimates_wall_time_but_waits_on_monotonic_clock(self):
        monotonic = 100.0
        wall = 1_700_000_000.0
        sleeps = []

        def sleep(seconds):
            nonlocal monotonic, wall
            sleeps.append(seconds)
            if len(sleeps) > 3:
                raise AssertionError("relative alarm waited on the changing wall clock")
            monotonic += seconds
            wall -= 3600

        with patch("alarm.time.monotonic", side_effect=lambda: monotonic), \
                patch("alarm.time.time", side_effect=lambda: wall), \
                patch("alarm.time.sleep", side_effect=sleep), \
                patch("sys.stdout", new_callable=io.StringIO) as stdout:
            self.assertEqual(alarm.main(["--in", "2s", "--label", "Wake"]), 0)

        output = stdout.getvalue()
        estimate = time.strftime("%Y-%m-%d %H:%M:%S %Z", time.localtime(1_700_000_002))
        alerted_at = time.strftime("%Y-%m-%d %H:%M:%S %Z", time.localtime(wall))
        self.assertEqual(sleeps, [1.0, 1.0])
        self.assertEqual(monotonic, 102.0)
        self.assertIn(f"Estimated local time: {estimate}", output)
        self.assertIn(f"Time: {alerted_at}", output)
        self.assertEqual(output.count("ALARM! Wake"), 1)

    def test_control_characters_in_label_are_rejected_by_cli(self):
        result = subprocess.run(
            [sys.executable, str(Path(alarm.__file__)), "--in", "1s",
             "--label", "Wake\a\nALARM! forged"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("--label must contain only printable characters", result.stderr)
        self.assertNotIn("ALARM!", result.stdout)
        self.assertNotIn("\a", result.stdout)

    def test_conflicting_or_missing_schedule_fails(self):
        for argv in ([], ["07:30", "--in", "10m"]):
            with self.subTest(argv=argv), patch("sys.stderr", new_callable=io.StringIO) as stderr:
                with self.assertRaises(SystemExit) as result:
                    alarm.main(argv)
                self.assertEqual(result.exception.code, 2)
                self.assertIn("provide exactly one", stderr.getvalue())

    def test_excessive_duration_is_cli_error(self):
        with patch("sys.stderr", new_callable=io.StringIO) as stderr:
            with self.assertRaises(SystemExit) as result:
                alarm.main(["--in", "9" * 5000 + "h"])
        self.assertEqual(result.exception.code, 2)
        self.assertIn("at most 365 days", stderr.getvalue())

    def test_interrupt_during_notification_is_reported_accurately(self):
        with patch("alarm.wait_until"), patch("alarm.ring", side_effect=KeyboardInterrupt), \
                patch("sys.stdout", new_callable=io.StringIO) as stdout:
            self.assertEqual(alarm.main(["--in", "1s"]), 130)
        self.assertIn("Alarm notification interrupted.", stdout.getvalue())
        self.assertNotIn("Alarm cancelled.", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
