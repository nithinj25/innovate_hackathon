# Allowed file extensions on `click.Path`

CLIs that load config or data files (`.json`, `.yaml`, `.tar.gz`) often check the file extension by hand in a callback after `click.Path` conversion. Putting the check in the type gives a consistent `Invalid value` error, removes the callback boilerplate, and lets `to_info_dict()` consumers see the rule.

## API

`click.Path` accepts a new keyword argument:

```
click.Path(..., extensions=('.json', '.yaml'))
```

- `extensions`: a sequence of allowed filename suffixes, each starting with a dot, such as `('.json', '.tar.gz')`. Defaults to `None`. With `None`, no extension check runs.
- The configured value is available as the attribute `click.Path(...).extensions`, typed `tuple[str, ...] | None`.
- When `extensions` is given, `click.Path(extensions=(...)).to_info_dict()` includes an `'extensions'` key.

Typical use:

```
@click.option("--cfg", type=click.Path(extensions=(".json",)))
```

## Behaviour

**Storing the argument**

- Any sequence of strings passed as `extensions` is stored as a tuple, keeping the given order and case. For example, `click.Path(extensions=('.json', '.yaml')).extensions == ('.json', '.yaml')`.
- `click.Path().extensions` is `None`.

**Validating the argument (at construction)**

- Every extension must start with `'.'`. `click.Path(extensions=('json',))` raises `ValueError` with the message `Extension 'json' must start with '.'.`
- An empty sequence is rejected. `click.Path(extensions=())` raises `ValueError` with the message `'extensions' must not be empty.`

**Accepting values**

- When `extensions` is set, the value is first decoded to a string with `os.fsdecode`. This applies to `str`, `bytes` and `os.PathLike` values.
- The value is accepted if it ends with any listed extension. The comparison ignores case in both directions:
  - `'cfg.JSON'` is accepted by `('.json',)`.
  - `'cfg.json'` is accepted by `('.JSON',)`.
- An accepted value is returned unchanged. `click.Path(dir_okay=False, extensions=('.json', '.tar.gz')).convert('cfg.JSON', None, None) == 'cfg.JSON'` and `.convert('dump.tar.gz', None, None) == 'dump.tar.gz'`.
- The file does not need to exist when `exists=False`.

**How matching works**

Matching is a plain suffix test on the whole value. It does not look only at the last extension.

- A multi-part suffix is matched as a whole. With `('.tar.gz',)`, `'a.tar.gz'` is accepted and `'a.gz'` is rejected.
- Directory components do not matter. With `('.json',)`, `'dir/sub/cfg.json'` is accepted and `'cfg.json.bak'` is rejected.

**Rejecting values**

- A value that ends in none of the listed extensions raises `click.BadParameter`. Its `str()` is the allowed-extension message (see Messages).
- The name prefix in the message follows the existing `click.Path` naming, title-cased:
  - `File` when `file_okay=True` and `dir_okay=False`.
  - `Directory` when `file_okay=False`.
  - `Path` otherwise.
- The filename is shown the same way existing `click.Path` errors display it, i.e. formatted with `click.format_filename`, then wrapped in `repr()` quotes.
- Examples:
  - `click.Path(dir_okay=False, extensions=('.json', '.tar.gz')).convert('cfg.txt', None, None)` fails with `File 'cfg.txt' does not have an allowed extension: '.json', '.tar.gz'.`
  - `click.Path(extensions=('.json',)).convert('a.txt', None, None)` fails with `Path 'a.txt' does not have an allowed extension: '.json'.`

**Order of checks**

- The extension check runs before the path is stat'ed. It also runs before every existence, file/directory and permission check.
- It uses the value as given, before `resolve_path` is applied.
- `click.Path(exists=True, extensions=('.json',)).convert('missing.txt', None, None)` fails with the allowed-extension message, not with "does not exist."
- A value that passes the extension check still goes through all the existing checks unchanged. With `exists=True`, `'missing.json'` fails with `Path 'missing.json' does not exist.`

**Dash handling**

- When `file_okay` and `allow_dash` are both true and the value is `'-'`, the extension check is skipped. `click.Path(allow_dash=True, extensions=('.json',)).convert('-', None, None) == '-'`.
- With `allow_dash=False`, `'-'` is checked like any other value. It fails with `Path '-' does not have an allowed extension: '.json'.`

**`path_type`**

- `path_type` still applies to accepted values. `click.Path(path_type=pathlib.Path, extensions=('.json',)).convert('a.json', None, None) == pathlib.Path('a.json')`.
- A `pathlib.Path` input is checked through `os.fsdecode`. `pathlib.Path('a.txt')` is rejected with `Path 'a.txt' does not have an allowed extension: '.json'.`

**Command line**

- Take an option `@click.option('--cfg', type=click.Path(extensions=('.json',)))`:
  - Invoked with `--cfg cfg.txt`, it exits with code 2. The output contains `Invalid value for '--cfg': Path 'cfg.txt' does not have an allowed extension: '.json'.`
  - Invoked with `--cfg cfg.json`, it passes `'cfg.json'` to the callback and exits with code 0.
- With `multiple=True`, each value is checked. `--cfg a.json --cfg b.txt` exits with code 2, and the error names `'b.txt'`.
- Values from an environment variable are checked the same way. An option with `envvar='CFG'`, run with `CFG=b.txt` in the environment, exits with code 2 and shows the same allowed-extension message.

**`to_info_dict()`**

- When `extensions` is given, `to_info_dict()` has an `'extensions'` key holding the stored tuple. `click.Path(dir_okay=False, extensions=('.json', '.tar.gz')).to_info_dict()['extensions'] == ('.json', '.tar.gz')`.
- When `extensions` is `None`, the key is absent. `click.Path().to_info_dict()` still equals `{'exists': False, 'file_okay': True, 'dir_okay': True, 'writable': False, 'readable': True, 'allow_dash': False, 'param_type': 'Path', 'name': 'path'}`.

**Backward compatibility**

- Without `extensions`, `click.Path` behaves exactly as before. `click.Path().convert('a.txt', None, None) == 'a.txt'`.
- Every existing error message is unchanged.
- `shell_complete` returns the same `CompletionItem` as before, whether or not `extensions` is set.

## Messages

    {name} {filename!r} does not have an allowed extension: {extensions}.

- `{name}` is the title-cased Path name: `File`, `Directory` or `Path`.
- `{filename!r}` is the repr of the value formatted with `click.format_filename`.
- `{extensions}` is the `repr()` of each configured extension, in the given order and case, joined with `', '`. For example: `'.json', '.tar.gz'`.

    Extension {extension!r} must start with '.'.

- `{extension!r}` is the repr of the first offending extension, e.g. `Extension 'json' must start with '.'.`

    'extensions' must not be empty.

- This text is used exactly as shown.

## Examples

| Type | Input | Result |
|---|---|---|
| `Path(dir_okay=False, extensions=('.json', '.tar.gz'))` | `'cfg.JSON'` | `'cfg.JSON'` |
| `Path(dir_okay=False, extensions=('.json', '.tar.gz'))` | `'dump.tar.gz'` | `'dump.tar.gz'` |
| `Path(dir_okay=False, extensions=('.json', '.tar.gz'))` | `'cfg.txt'` | `BadParameter`: `File 'cfg.txt' does not have an allowed extension: '.json', '.tar.gz'.` |
| `Path(extensions=('.tar.gz',))` | `'a.gz'` | rejected |
| `Path(extensions=('.json',))` | `'cfg.json.bak'` | rejected |
| `Path(exists=True, extensions=('.json',))` | `'missing.txt'` | `Path 'missing.txt' does not have an allowed extension: '.json'.` |
| `Path(exists=True, extensions=('.json',))` | `'missing.json'` | `Path 'missing.json' does not exist.` |
| `Path(allow_dash=True, extensions=('.json',))` | `'-'` | `'-'` |
| `Path(path_type=pathlib.Path, extensions=('.json',))` | `'a.json'` | `pathlib.Path('a.json')` |
| `Path(extensions=('json',))` | (construction) | `ValueError`: `Extension 'json' must start with '.'.` |
| `Path(extensions=())` | (construction) | `ValueError`: `'extensions' must not be empty.` |

The following are out of scope:

- Filtering shell completion candidates by extension; `shell_complete` stays unchanged.
- Showing the allowed extensions in help text or the metavar.
- Any special handling for prompts or `show_default` beyond normal conversion.
- Adding `extensions` to `click.File`.
- Glob or regex patterns, and treating a bare string passed as `extensions` specially.
- Exempting existing directories from the check.
