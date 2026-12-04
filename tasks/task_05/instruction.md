# Terminal hyperlinks in `click.style`

Terminals such as iTerm2, GNOME Terminal, Windows Terminal and kitty can show clickable links through the OSC 8 escape sequence. CLIs often want to link to docs or dashboards without printing a long raw URL. Today users must build the escape sequence by hand. click's ANSI stripping also does not recognise this markup, so it leaks into piped or captured output. It also makes width calculations wrong: 37 instead of 4 for a link whose visible text is `docs`.

## API

- `click.style(text, ..., hyperlink=None, reset=True)` takes a new keyword argument, `hyperlink`. It may be placed before `reset` in the signature or be keyword-only; callers always pass it by keyword. When it is a URL string, the styled text is wrapped in an OSC 8 hyperlink pointing at that URL.
- `click.secho(message, hyperlink=..., **styles)` forwards `hyperlink` to `click.style`, like every other style keyword.
- `click.unstyle(text)` also removes OSC 8 hyperlink markup.
- The helpers `strip_ansi(text)` and `term_len(text)` in `click._compat` also ignore OSC 8 hyperlink markup.
- The `click.style` docstring gains a `:param hyperlink:` entry and a `versionchanged` note.

User documentation should include this paragraph:

> Terminal hyperlinks: many modern terminals, such as iTerm2, GNOME Terminal, Windows Terminal and kitty, support clickable links through the OSC 8 escape sequence. Pass ``hyperlink`` to :func:`style` or :func:`secho` to make the styled text link to a URL, for example ``click.secho('Read the docs', hyperlink='https://click.palletsprojects.com', fg='blue', underline=True)``. The text the user sees stays short, and clicking it opens the URL. Terminals that don't support OSC 8 show only the text. Like colors, the link markup is removed by :func:`unstyle`, and :func:`echo` removes it when the output is not an interactive terminal or when ``color=False`` is passed, so piped output and :class:`~click.testing.CliRunner` results contain only the visible text. The URL must be a non-empty string without control characters; otherwise a :exc:`ValueError` is raised.

## Behaviour

All strings below are written as Python literals. `ESC` is `\x1b` and `BEL` is `\x07`.

**Emitting links**

- The output has three parts in this order:
  1. The open sequence `ESC ] 8 ; ; URL ESC \`, with an empty params field.
  2. The text.
  3. The close sequence `ESC ] 8 ; ; ESC \`.
- `click.style('docs', hyperlink='https://example.com', reset=False)` returns exactly `'\x1b]8;;https://example.com\x1b\\docs\x1b]8;;\x1b\\'`.
- With the default `reset=True`, the reset-all code `\x1b[0m` comes after the close sequence: `click.style('docs', hyperlink='https://example.com')` returns `'\x1b]8;;https://example.com\x1b\\docs\x1b]8;;\x1b\\\x1b[0m'`.
- When combined with other styles, all SGR codes come first, in their existing order, followed by the link open sequence. `click.style('docs', fg='red', bold=True, hyperlink='https://example.com')` returns `'\x1b[31m\x1b[1m\x1b]8;;https://example.com\x1b\\docs\x1b]8;;\x1b\\\x1b[0m'`.
- `hyperlink` defaults to `None`. With `None`, the output is exactly what `click.style` returns today:
  - `click.style('docs', fg='red')` returns `'\x1b[31mdocs\x1b[0m'`.
  - `click.style('docs', hyperlink=None)` returns `'docs\x1b[0m'`.
- Non-string text is converted with `str()` before it is wrapped. `click.style(42, hyperlink='https://example.com', reset=False)` returns `'\x1b]8;;https://example.com\x1b\\42\x1b]8;;\x1b\\'`.
- Empty text is still wrapped. `click.style('', hyperlink='https://example.com', reset=False)` returns `'\x1b]8;;https://example.com\x1b\\\x1b]8;;\x1b\\'`.
- The URL is written unchanged, including any `;`, `?`, `=` or non-ASCII characters. `click.style('x', hyperlink='https://example.com/a;b?q=ü', reset=False)` returns `'\x1b]8;;https://example.com/a;b?q=ü\x1b\\x\x1b]8;;\x1b\\'`.

**Validation**

- `click.style` raises `ValueError` with the message below in two cases:
  - `hyperlink` is an empty string.
  - `hyperlink` contains any character with a code point below 32 or equal to 127, for example `'\x1b'`, `'\x07'` or `'\n'`.
- For `hyperlink=''`, `str(exc)` is `"'' is not a valid hyperlink URL."`.

**Stripping**

- `click.unstyle` and `strip_ansi` remove both the link markup and the SGR codes:
  - `click.unstyle(click.style('docs', fg='red', hyperlink='https://example.com'))` returns `'docs'`.
  - `strip_ansi('\x1b]8;;https://example.com\x1b\\docs\x1b]8;;\x1b\\')` returns `'docs'`.
- A URL containing `;` is removed completely. Unstyling the `a;b?q=ü` example above returns `'x'`.
- Stripping also recognises OSC 8 sequences that have a non-empty params field, and sequences that end with `BEL` instead of `ESC \`. `click.unstyle('\x1b]8;id=1;https://example.com\x07docs\x1b]8;;\x07')` returns `'docs'`.
- `term_len` counts only the visible text:
  - `term_len(click.style('docs', fg='red', hyperlink='https://example.com'))` is `4`.
  - `term_len('\x1b]8;;https://example.com\x1b\\docs\x1b]8;;\x1b\\')` is `4`.
- Strings without OSC 8 sequences are stripped exactly as today:
  - `click.unstyle('\x1b[1mbold\x1b[0m')` returns `'bold'`.
  - `click.unstyle('plain ; text')` returns `'plain ; text'`.

**Echo, secho and CliRunner**

- `click.echo` removes link markup whenever it removes colour codes: with `color=False`, for non-tty output, and by default under `CliRunner`.
- With `buf = io.StringIO()`, `click.echo(click.style('docs', hyperlink='https://example.com'), file=buf, color=False)` writes exactly `'docs\n'`.
- With `color=True`, the same call writes `click.style('docs', hyperlink='https://example.com') + '\n'` unchanged.
- Take a command whose body is `click.secho('docs', hyperlink='https://example.com', fg='green')`:
  - `CliRunner().invoke(cli).output` is `'docs\n'`.
  - `CliRunner().invoke(cli, color=True).output` is `click.style('docs', fg='green', hyperlink='https://example.com') + '\n'`.
- `click.secho` with a bytes message ignores `hyperlink`, matching the existing rule that bytes are not styled. A command running `click.secho(b'docs', hyperlink='https://example.com')` gives `CliRunner().invoke(cli).stdout_bytes == b'docs\n'`.

## Messages

    {hyperlink!r} is not a valid hyperlink URL.

`{hyperlink!r}` is replaced by the `repr()` of the rejected `hyperlink` value, for example `''` or `'a\nb'`.

## Examples

| Call | Result |
|---|---|
| `click.style('docs', hyperlink='https://example.com', reset=False)` | `'\x1b]8;;https://example.com\x1b\\docs\x1b]8;;\x1b\\'` |
| `click.style('docs', hyperlink='https://example.com')` | `'\x1b]8;;https://example.com\x1b\\docs\x1b]8;;\x1b\\\x1b[0m'` |
| `click.style('docs', fg='red', bold=True, hyperlink='https://example.com')` | `'\x1b[31m\x1b[1m\x1b]8;;https://example.com\x1b\\docs\x1b]8;;\x1b\\\x1b[0m'` |
| `click.style('docs', hyperlink='')` | `ValueError: '' is not a valid hyperlink URL.` |
| `click.unstyle('\x1b]8;id=1;https://example.com\x07docs\x1b]8;;\x07')` | `'docs'` |
| `term_len(click.style('docs', fg='red', hyperlink='https://example.com'))` | `4` |

The following are out of scope:

- Detecting whether the terminal supports OSC 8, or any fallback that prints the URL.
- Stripping OSC sequences other than OSC 8, such as the window-title sequence OSC 0.
- Validating non-string `hyperlink` values, or URL syntax and schemes beyond the control-character check.
- Emitting `id=` or any other params; the emitted params field is always empty.
- Hyperlinks in help text, option or parameter declarations, prompts, progress bars, or shell completion.
- Parameter features such as info dicts, envvars, defaults, prompting, `multiple`, `nargs` and `show_default`.
