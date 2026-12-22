# Terminal alarm clock

A dependency-free Python CLI for one foreground alarm. Schedule a local clock time or start a countdown.

## Quick start

From the repository directory, run this two-second alarm with Python 3:

```sh
python3 alarm.py --in 2s --label "Demo"
```

![Terminal showing a two-second countdown, its estimated local deadline, and a single labeled alarm with its actual alert time](docs/alarm-demo.png)

[Download the recorded engineering exercise](https://github.com/kabbersokhi-boop/python-terminal-alarm-clock/releases/download/engineering-exercise/Alarm_Clock.mp4) to see the requirements discussion, implementation, review, and validation.

## Usage

```sh
python3 alarm.py 07:30 --label "Leave for train"
python3 alarm.py --in 10m
python3 alarm.py --help
```

- Use one scheduling mode. A clock time uses local 24-hour `HH:MM`. A match in the current minute schedules tomorrow, even at second zero. A duration uses a positive whole number followed by `s`, `m`, or `h`, up to 365 days.
- The command confirms the scheduled local time or shows an estimated local deadline for a countdown. Keep it running until it rings, or press Ctrl+C to cancel.
- The optional label accepts printable characters. The alert includes the label and actual local alert time. A terminal receives three BEL characters about one second apart. Redirected stdout receives one visible alert and zero BEL characters.

| Exit code | Meaning |
| --- | --- |
| `0` | Alarm completed or help displayed |
| `2` | Missing, conflicting, malformed, or out-of-range arguments |
| `130` | Ctrl+C cancelled the wait or interrupted notification |

## Verification

```sh
python3 -m unittest -v
```

All **17 tests passed** in the Linux clean checkout. The suite covers input validation, exact-time and midnight boundaries, daylight-saving transitions, clock changes, waiting, and terminal output. CLI acceptance checks confirmed a short alarm, exit `2` for invalid input, exit `130` for Ctrl+C, and exactly one visible alert with zero BEL characters when redirected.

A pseudo-terminal received three BEL characters. **Audible playback remains unverified** and depends on terminal settings. The visible alert is always printed.

## Design decisions and limitations

- **Local wall time for clock alarms.** The waiting loop sleeps for up to one second between checks, so a forward clock change can make an alarm due and a backward change can delay it. The resolved deadline stays fixed if the system timezone changes. Daylight-saving resolution uses the system's local-time rules. An upcoming skipped time produces an error. For a repeated time, the next valid occurrence is selected, subject to the current-minute rule.
- **Monotonic time for countdowns.** A wall-clock change can make the displayed local estimate stale. Elapsed timing continues on its monotonic deadline. On Linux, the countdown pauses during system suspend. An overdue wall-clock alarm can fire after wake.
- **One foreground process.** Python's standard library is enough for the scope. Keep the process running to receive the alert. The application stores no alarms and includes no background service or custom audio integration.

## AI-assisted development

I set the scope, approved the implementation, and asked Codex to review the code against the acceptance criteria. The review found two daylight-saving boundary defects. I also asked for a stronger regression that drives the CLI entry point, moves wall time backward, and checks that the monotonic countdown still produces exactly one alert.
