# Deduplicate values for multiple options and variadic arguments

Today `--tag a --tag b --tag a` gives `('a', 'b', 'a')`, so every command that treats repeated values as a set needs its own callback to remove duplicates. A new `unique` keyword does this in one place. It works after type conversion and also applies to values that come from defaults and environment variables.

## API

`click.Parameter` gets a new keyword argument, `unique`, which defaults to `False`. Because `click.Option` and `click.Argument` are parameters, both accept it, and so do the `click.option` and `click.argument` decorators:

```
click.Option(['--tag'], multiple=True, unique=True)
click.Argument(['files'], nargs=-1, unique=True)

@click.option('--tag', multiple=True, unique=True)
@click.argument('files', nargs=-1, unique=True)
```

- **`Parameter.unique` attribute:** every parameter has this boolean attribute. It is `False` unless `unique=True` was passed. For example, `click.Option(['--tag'], multiple=True, unique=True).unique` is `True`.
- **`Parameter.to_info_dict()`:** when `unique=True`, the result includes the key `'unique'` with the value `True`. When `unique` is `False`, the key is absent.

## Behaviour

**Default (`unique=False`)**

- Nothing changes. Repeated values are kept exactly as today.
- For example, `@click.option('--tag', multiple=True)` invoked with `--tag a --tag b --tag a` still passes `('a', 'b', 'a')`.

**Deduplication with `unique=True`**

- Repeated values are removed and the first occurrence of each value is kept, in its original order.
- The result passed to the command is always a tuple.

**Comparison happens after type conversion**

- Values are compared after they are converted, so inputs that convert to the same value are duplicates.
  - With `type=int`, the inputs `1` and `01` both become `1` and count as one value.
- Values are compared with `==`, not by hashing, so unhashable converted values work and do not raise.
  - Example: lists produced by a custom type function.
- With `multiple=True` and `nargs` greater than 1, each converted tuple is compared as a whole.
  - `(1, 2)` and `(2, 1)` are different values.
  - Two `(1, 2)` entries are duplicates.

**Every value source is deduplicated**

- Values from the command line.
- Values from the `default`. For example, `default=('a', 'b', 'a')` gives `('a', 'b')` when no arguments are passed.
- Values from an environment variable given by `envvar`. For example, `TAGS='a b a'` gives `('a', 'b')`.

**Interaction with callback**

- The parameter callback receives the already deduplicated tuple.

**Interaction with required**

- The required check runs on the deduplicated value.
- When no values are given, the result is the empty tuple `()`.
- With `required=True` on `@click.argument('files', nargs=-1, unique=True)`:
  - Invoking with no arguments exits with code 2 and the output contains `Missing argument`.
  - Invoking with `x x` passes `('x',)`.

**Conversion errors**

- Conversion errors are reported exactly as today.
- For example, with `type=int` and the inputs `--n 1 --n x`, the command exits with code 2 and the output contains `Invalid value for`.

**Validation at construction time**

- `unique=True` is only allowed on a parameter that has `multiple=True` or `nargs=-1`.
- Any other use raises `TypeError` when the parameter is created (message below). This includes:
  - `click.Option(['--name'], unique=True)`
  - `click.Option(['--p'], nargs=2, unique=True)`
  - `click.Argument(['name'], unique=True)`
- An explicit `unique=False` is always accepted on any parameter and behaves exactly as today:
  - `click.Option(['--name'], unique=False)`
  - `click.Argument(['name'], unique=False)`

**Help output is unchanged**

- `--help` output is identical character for character to the same parameter declared without `unique`.
- This holds even with `show_default=True` and a default such as `('a', 'a')`. The displayed default is not deduplicated.

## Messages

The `TypeError` raised for invalid use of `unique=True` has exactly this message, with no placeholders:

    'unique' is only valid with 'multiple' or nargs=-1.

## Examples

| Declaration | Input | Value passed |
|---|---|---|
| `@click.option('--tag', multiple=True, unique=True)` | `--tag a --tag b --tag a` | `('a', 'b')` (the command can echo `repr(tag)` as `('a', 'b')`, exit code 0) |
| `@click.argument('files', nargs=-1, unique=True)` | `x y x z y` | `('x', 'y', 'z')` |
| `@click.argument('files', nargs=-1, unique=True)` | *(nothing)* | `()` |
| `@click.option('--n', type=int, multiple=True, unique=True)` | `--n 1 --n 01 --n 2` | `(1, 2)` |
| `@click.option('--pt', type=int, nargs=2, multiple=True, unique=True)` | `--pt 1 2 --pt 1 2 --pt 2 1` | `((1, 2), (2, 1))` |
| `@click.option('--tag', multiple=True, unique=True, default=('a', 'b', 'a'))` | *(nothing)* | `('a', 'b')` |
| `@click.option('--tag', multiple=True, unique=True, envvar='TAGS')` with `TAGS='a b a'` | *(nothing)* | `('a', 'b')` |
| same option as row 1 plus `callback=lambda ctx, param, value: value + ('end',)` | `--tag a --tag a` | `('a', 'end')` |
| `@click.option('--x', type=lambda s: s.split(','), multiple=True, unique=True)` | `--x a,b --x a,b --x c` | `(['a', 'b'], ['c'])` |

## Out of scope

The following are out of scope:

- How `unique` interacts with prompting.
- Changes to help text or to how `show_default` renders defaults.
- Shell completion filtering out values that were already given.
- Boolean or flag options with `multiple=True`.
- Raising errors or warnings when duplicates are found. Duplicates are dropped silently.
- Custom key functions or case-insensitive comparison beyond what type conversion already does.
- Any change to how values are type-converted or to how a missing value is determined.
