# Terminal alarm clock

A dependency-free Python CLI for one foreground alarm. Keep the command running until it rings; it does not save alarms or run as a background service.

## Usage

Run from this directory with Python 3:

```sh
python alarm.py 07:30
python alarm.py 07:30 --label "Leave for train"
python alarm.py --in 10m
python alarm.py --in 30s --label "Check the oven"
python alarm.py --help
```

Provide exactly one schedule: a local 24-hour `HH:MM` time or `--in` followed by a positive whole number and `s`, `m`, or `h`. Durations cannot exceed 365 days. `--label` is optional and accepts printable characters only; control characters, including newlines and BEL, are rejected.

A clock time means its next occurrence after the current minute. If it is already `07:30:00` or later in the `07:30` minute, `07:30` means tomorrow. The command confirms the resolved local date and time before waiting. Relative alarms show an **estimated** local deadline. Press Ctrl+C to cancel.

At the deadline, the CLI prints one visible `ALARM!` notification with the label and actual local alert time. When stdout is a terminal, it also emits three BEL (`\a`) characters, one second apart. Redirected stdout receives the visible notification without BEL characters.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Alarm completed, or `--help` displayed. |
| `2` | Missing, conflicting, malformed, or out-of-range arguments. |
| `130` | Ctrl+C cancelled the wait or interrupted notification. |

## Design decisions and limits

- Clock-time alarms use the system's local wall clock. The waiting loop rechecks it at most one second apart, so moving the wall clock forward can make an alarm due sooner and moving it backward can delay it. A timezone change while the command is running does not recalculate the already resolved deadline.
- Relative alarms use `time.monotonic()` for their elapsed deadline. Their displayed local estimate can become stale after a wall-clock or timezone change.
- Local daylight-saving conversion uses the operating system's rules. An upcoming local time that does not exist is rejected. If a time occurs twice, the next valid occurrence is selected, except that a match in the current minute means tomorrow. There is no custom timezone option.
- The process cannot alert while it is stopped or the computer is asleep. On Linux, the monotonic relative countdown pauses during system suspend and resumes after wake; a local wall alarm can become due during suspend and alert after wake.
- BEL emission was verified in a pseudo terminal, and the no-BEL redirected output was verified. Audible playback was **not** verified: terminal settings may mute BEL. The printed notification is the fallback.

## Tests

```sh
python -m unittest -v
```

The standard-library tests cover parsing, exact-time and midnight boundaries, daylight-saving cases, clock changes, waiting, label validation, and terminal output. CLI acceptance checks in this session covered a short alarm, exit status `2` for invalid input, exit status `130` for Ctrl+C, and one visible alert with no BEL characters when stdout was redirected.

## Engineering trade-offs and AI-assisted development

The single-file application and standard-library tests fit a short engineering exercise. It uses a one-second polling sleep, terminal BEL, and a visible fallback instead of threading, persistence, platform audio APIs, or external packages. This keeps the CLI easy to run and inspect, with the foreground and sound limits described above.

A human set and approved the scope, refined the edge cases, approved implementation, and froze functionality before this documentation pass. AI assistance implemented the CLI and tests, performed a critical review that found and fixed daylight-saving scheduling defects, and completed the requested regression and CLI acceptance checks. Passing tests and verified BEL bytes establish the reported behaviors; they do not establish that every terminal will play audible sound.
