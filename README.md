# nixlog

A small, dependency-free library for error output in Python command-line programs.

`nixlog` writes errors, warnings, causes and hints to standard error. Terminal
output can use colour and wrapping; redirected output uses plain text. Wording,
separators and wrapping are configurable.

## Install

```sh
pip install git+https://github.com/oversonv/nixlog.git
```

Or from a checkout:

```sh
git clone https://github.com/oversonv/nixlog.git
pip install ./nixlog
```

## Usage

```python
import nixlog

nixlog.err("cannot open config file", "/etc/app.toml: Permission denied",
           hint="run with --config PATH or fix the file mode")
nixlog.warn("channel 'legacy' is deprecated", hint="use 'spkg' instead")
```

Terminal output looks like this:

```
Error: cannot open config file
    More: /etc/app.toml: Permission denied

hint – run with --config PATH or fix the file mode
Warning: channel 'legacy' is deprecated

hint – use 'spkg' instead
```

When stderr is redirected or piped, the same calls write plain text:

```
Error: cannot open config file
More: /etc/app.toml: Permission denied
hint – run with --config PATH or fix the file mode
Warning: channel 'legacy' is deprecated
hint – use 'spkg' instead
```

`nixlog.err`, `nixlog.warn` and `nixlog.config` are aliases for
`nixlog.nix_error`, `nixlog.nix_warning` and `nixlog.nix_config`.

## Rendering and exceptions

`render_error()` and `render_warning()` return text without writing it. Both accept
`stream=`, `color=` and `width=` overrides. `nix_error()` and `nix_warning()` accept
the same overrides and write the result to the supplied stream or `sys.stderr`.
Warnings can take positional causes just like errors.

```python
import nixlog

text = nixlog.render_error("cannot load settings", "file not found", color=False)
```

`nixlog.render_exception(error)` formats an exception and its cause chain.
Use `traceback=True` to include a standard-library traceback. `nixlog.err(error)`
also accepts an exception. `nixlog.excepthook` can be assigned to `sys.excepthook`.

## Configuration

Use `nixlog.config` with a class or mapping. Unknown option names raise
`ValueError`; private names and class methods are ignored.

```python
import nixlog

@nixlog.config
class Style:
    error_title = "Fatal"
    warning_title = "Heads up"
    separator = " → "
    wrap = False
    text_color = "\033[37m"
    hint_color = "\033[38;5;117m\033[1m"
```

| Option | Default | Meaning |
|---|---|---|
| `error_title` / `warning_title` | `Error` / `Warning` | Head label |
| `separator` | `: ` | Between error, warning, cause and text |
| `error_color` / `warning_color` | blue / cyan-bold | Label colour |
| `text_color` | light grey | Message text |
| `hint_color` | bold sky blue | Hint label |
| `wrap` | `True` | Wrap to terminal width |

Per-call overrides are `hint=`, `wrap=`, `stream=`, `color=` and `width=`. Long
words such as paths and URLs stay intact and can extend beyond the terminal width.

`nixlog.options()` returns a copy of the active settings. `nixlog.reset()` restores
every option to its default; `nixlog.reset(only="wrap")` resets one option.
`nixlog.style(...)` temporarily applies settings as a context manager or decorator
and restores them when the scope ends.

## Behaviour notes

- Errors, warnings and exception hooks write to `sys.stderr` by default.
- Plain output uses `Error:` / `Warning:` and `More:` labels.
- `NO_COLOR` disables colour. `FORCE_COLOR`, `CLICOLOR_FORCE`, `COLORTERM` and
  `TERM` are used to detect colour support. The hint label is bold sky blue.
- Width comes from the stream and falls back to 80 columns when unavailable.
- Tabs expand to four spaces. Combining and fullwidth characters are measured by
  display columns when wrapping terminal output.
- Message, causes and hints are converted with `str()`.
- Runtime dependencies: none.

## Development

```sh
python -m pip install -e ".[dev]"
python -m pytest
ruff check src tests
mypy src
```

See [docs/API-PLAN.md](docs/API-PLAN.md) for the remaining roadmap.

## License

[MIT](LICENSE)
