"""A small, foreground-only alarm clock for the terminal."""

import argparse
import datetime as dt
import re
import sys
import time


MAX_DURATION_SECONDS = 365 * 24 * 60 * 60
DURATION_UNITS = {"s": 1, "m": 60, "h": 60 * 60}


def parse_clock_time(value):
    """Return (hour, minute) for a strict 24-hour HH:MM value."""
    if not re.fullmatch(r"\d{2}:\d{2}", value):
        raise ValueError("time must be in 24-hour HH:MM format")
    hour, minute = map(int, value.split(":"))
    if hour > 23 or minute > 59:
        raise ValueError("time must be between 00:00 and 23:59")
    return hour, minute


def parse_duration(value):
    """Return seconds for a positive duration such as 30s, 10m, or 2h."""
    match = re.fullmatch(r"([1-9][0-9]*)([smh])", value)
    if not match:
        raise ValueError("duration must be a positive number followed by s, m, or h")
    digits, unit = match.groups()
    # Also avoid Python's integer-string conversion limit for enormous inputs.
    if len(digits) > 9:
        raise ValueError("duration must be at most 365 days")
    seconds = int(digits) * DURATION_UNITS[unit]
    if seconds > MAX_DURATION_SECONDS:
        raise ValueError("duration must be at most 365 days")
    return seconds


def next_clock_alarm(clock_time, now_wall, *, localtime=time.localtime, mktime=time.mktime):
    """Return the timestamp of the next local HH:MM, strictly after now_wall.

    A time in the current minute has already arrived, even at second zero,
    so its next occurrence is tomorrow.
    """
    hour, minute = parse_clock_time(clock_time)
    current = localtime(now_wall)
    today = dt.date(current.tm_year, current.tm_mon, current.tm_mday)

    for day in (today, today + dt.timedelta(days=1)):
        # A match in the current minute always means tomorrow, even when a
        # daylight-saving transition will repeat the minute later today.
        if day == today and (current.tm_hour, current.tm_min) == (hour, minute):
            continue

        candidates = set()
        for isdst in (-1, 0, 1):
            candidate = mktime((day.year, day.month, day.day, hour, minute, 0, 0, 0, isdst))
            resolved = localtime(candidate)
            if (resolved.tm_year, resolved.tm_mon, resolved.tm_mday,
                    resolved.tm_hour, resolved.tm_min) == (
                    day.year, day.month, day.day, hour, minute):
                candidates.add(candidate)

        if not candidates:
            if day == today and (current.tm_hour, current.tm_min) > (hour, minute):
                continue  # Today's nonexistent time is already in the past.
            raise ValueError("that local time does not exist on the scheduled date")
        future = [candidate for candidate in candidates if candidate > now_wall]
        if future:
            return min(future)

    raise RuntimeError("could not schedule the next alarm")


def wait_until(deadline, *, clock, sleep):
    """Wait for a deadline, checking the selected clock at least once a second."""
    while (remaining := deadline - clock()) > 0:
        sleep(min(remaining, 1.0))


def ring(label, *, output=None, sleep=time.sleep):
    if output is None:
        output = sys.stdout
    message = "ALARM!" if not label else f"ALARM! {label}"
    alerted_at = time.strftime("%Y-%m-%d %H:%M:%S %Z", time.localtime(time.time()))
    print(f"\n{'=' * 40}\n{message}\nTime: {alerted_at}\n{'=' * 40}",
          file=output, flush=True)
    if output.isatty():
        for attempt in range(3):
            output.write("\a")
            output.flush()
            if attempt < 2:
                sleep(1)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Set one foreground alarm. Keep this command running until it rings.",
        epilog='Examples: alarm.py 07:30 --label "Leave for train"; alarm.py --in 10m',
    )
    parser.add_argument("time", nargs="?", help="next local time in 24-hour HH:MM format")
    parser.add_argument("--in", dest="duration", metavar="DURATION",
                        help="relative duration, such as 30s, 10m, or 2h")
    parser.add_argument("--label", default="", help="message shown when the alarm rings")
    args = parser.parse_args(argv)

    if (args.time is None) == (args.duration is None):
        parser.error("provide exactly one of HH:MM or --in DURATION")
    if not args.label.isprintable():
        parser.error("--label must contain only printable characters")

    try:
        if args.duration is not None:
            seconds = parse_duration(args.duration)
            deadline = time.monotonic() + seconds
            clock = time.monotonic
            estimated = time.strftime("%Y-%m-%d %H:%M:%S %Z",
                                      time.localtime(time.time() + seconds))
            print(f"Alarm set for {args.duration} from now. "
                  f"Estimated local time: {estimated}. Press Ctrl+C to cancel.", flush=True)
        else:
            deadline = next_clock_alarm(args.time, time.time())
            clock = time.time
            scheduled = time.strftime("%Y-%m-%d %H:%M:%S %Z", time.localtime(deadline))
            print(f"Alarm set for {scheduled}. Press Ctrl+C to cancel.", flush=True)
    except (ValueError, OverflowError, OSError) as error:
        parser.error(str(error))

    try:
        wait_until(deadline, clock=clock, sleep=time.sleep)
    except KeyboardInterrupt:
        print("\nAlarm cancelled.")
        return 130
    try:
        ring(args.label)
    except KeyboardInterrupt:
        print("\nAlarm notification interrupted.")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
