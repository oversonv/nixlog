# nixlog

A small module for beautiful error output in Python!

`nixlog` prints CLI errors, causes and hints the way modern tools do: an accented
head line, indented continuation lines, and a detached `hint` — with zero
dependencies. Colour, icons, wording and width are all configurable, and output
degrades to plain text when stderr is not a terminal.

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
import nixlog as nix

nix.err("cannot open config file", "/etc/app.toml: Permission denied",
        hint="run with --config PATH or fix the file mode")

nix.warn("channel 'legacy' is deprecated", hint="use 'spkg' instead")
```

`nix.err`, `nix.warn` and `nix.config` are the same objects as `nix_error`,
`nix_warning` and `nix_config`, so `import nixlog` and call whichever spelling
reads better. The package is the only import name: there is no top-level `nix`.

On a terminal this renders as:

```
× Error – cannot open config file
    More – /etc/app.toml: Permission denied

hint – run with --config PATH or fix the file mode
! Warning – channel 'legacy' is deprecated

hint – use 'spkg' instead
```

When stderr is redirected or piped, the same call writes plain text instead:

```
Error: cannot open config file
More: /etc/app.toml: Permission denied
hint: run with --config PATH or fix the file mode
```

### Configuration

Decorator on a plain class; unknown option names raise `ValueError`.

```python
import nixlog as nix

@nix.config
class Style:
    error_title = "Fatal"
    error_icon = "✖"
    warning_title = "Heads up"
    separator = " → "
    wrap = False          # keep messages on one line
    text_color = "\033[37m"
    hint_color = "\033[33m\033[1m"
```

| Option | Default | Meaning |
|---|---|---|
| `error_title` / `warning_title` | `Error` / `Warning` | Head label |
| `error_icon` / `warning_icon` | `×` / `!` | Head glyph |
| `separator` | ` – ` | Between label and text |
| `error_color` / `warning_color` | blue / cyan-bold | Accent for label |
| `line_color` | light grey | Colour of icons and indentation |
| `text_color` | light grey | Colour of message body |
| `hint_color` | cyan-bold | Colour of the `hint` label |
| `wrap` | `True` | Soft-wrap to terminal width |

Per-call overrides: `hint=` and `wrap=`. Call `nix.reset()` to restore every
option to its default.

## Behaviour notes

- Everything goes to `sys.stderr`.
- Icons are terminal-only: the plain fallback prints `Error:` / `Warning:` labels.
- Colour is skipped when `NO_COLOR` is set or `TERM=dumb`.
- Line width comes from the stream; falls back to 80 columns when it is not a tty.
- Tabs are expanded to 4 spaces before measuring, so wrapping stays aligned.
- Message, causes and hints are converted with `str()`.

## Roadmap

Known renderer bugs and the API gaps behind them are tracked in
[docs/API-PLAN.md](docs/API-PLAN.md).

## Development

```sh
pip install -e . pytest
pytest
```

Layout: `src/nixlog/_core.py` (renderer) re-exported by `src/nixlog/__init__.py`,
`tests/` (pytest), PEP 621 `pyproject.toml`, MIT licensed.

## License

[MIT](LICENSE)
