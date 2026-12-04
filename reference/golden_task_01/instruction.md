# Add a `Duration` parameter type

Command line tools often accept timeouts, intervals and retention periods. Click has no
built-in way to read them, so add a new public parameter type, `click.Duration`, that turns
compact text such as `1h30m` into a `datetime.timedelta`.

## API

`click.Duration()` takes no parameters. An instance can be used as the `type` of any option
or argument, like the other Click types. Its `name` is `"duration"`, so help output shows the
metavar `DURATION`. Its `repr()` is `Duration`.

## Accepted values

- A duration is one or more components. A component is a whole number directly followed by a
  unit: `w` (weeks), `d` (days), `h` (hours), `m` (minutes) or `s` (seconds).
- Components are written from the largest unit to the smallest, and each unit appears at most
  once. Their values are added together.
- Units are case-insensitive: `1H30M` equals `1h30m`.
- A whole number with no unit at all is a number of seconds: `90` equals `90s`.
- Zero is allowed (`0s`, `0`), and an amount may be larger than the next unit (`90m`).
- A value that is already a `timedelta`, such as a default, is returned unchanged.

Because it behaves like any other type, string defaults, environment variables and
`multiple=True` work as usual.

## Rejected values

Everything else is invalid, including:

- units out of order (`30m1h`) or repeated (`1h1h`)
- a unit without a number (`h`), an unknown unit (`5x`), or a trailing number after a
  component (`1h30`)
- fractions (`1.5h`), signs (`-5s`, `+5s`), and empty text
- whitespace anywhere, including around the value (`1h 30m`, ` 5s`)
- digits other than the ASCII digits `0` to `9`
- durations too large for a `timedelta`, however many digits they have

An invalid value fails like an invalid value of any other Click type, with the message:

    {value!r} is not a valid duration.

## Examples

With an option declared as `--timeout` of type `click.Duration()`:

| Input | Result |
|---|---|
| `--timeout 1h30m` | `timedelta(hours=1, minutes=30)` |
| `--timeout 2W1d` | `timedelta(days=15)` |
| `--timeout 45` | `timedelta(seconds=45)` |
| `--timeout 30m1h` | exit code 2, `Error: Invalid value for '--timeout': '30m1h' is not a valid duration.` |

Minimum and maximum limits, shell completion, how a `timedelta` default is displayed in help,
and choosing this type automatically from a `timedelta` default are not part of this change.
