# nixlog — API fix plan

Plan for the findings from the v0.1.0 review (renderer at commit `e77172ca`).
Ordered by value: renderer correctness first, then the API gaps that block
testing and integration, then release hygiene.

Compatibility rule: `nix_error` / `nix_warning` / `nix_config` keep their current
signatures and behaviour in every milestone. Everything else is additive until
`1.0`. The only removal is the never-released `nixlog.nix` facade (done in M0).

---

## M0 — single import name (done)

- One module: `nixlog`. `src/nixlog/nix.py` is gone.
- `nixlog.err`, `nixlog.warn`, `nixlog.config` are aliases of the `nix_*` objects,
  not copies (`nixlog.err is nixlog.nix_error`).
- Documented convention for the short spelling: `import nixlog as nix`.
- Regression guard: `test_public_api` asserts `not hasattr(nixlog, "nix")`.

---

## M1 — renderer correctness (no API change)

### 1.1 Wrapping is blind to ANSI — **bug**

`_emit()` passes the raw message to `textwrap.wrap()`. Escape bytes are counted as
visible characters, so wrapping happens too early, and `break_long_words=True` can
split a coloured token across lines. The style is not reopened on the continuation
line and the final line ends with a doubled reset. Observed at width 40:

```
× Error – cannot read <ESC>[1;31m/a/very/lo<ESC>[0m
          ng/path/that/exceeds/the/avai<ESC>[0m
          e.toml<ESC>[0m<ESC>[0m
```

Fix: wrap over a style-aware token stream instead of the raw string.

- `_split_style(text) -> list[tuple[str, str]]` — `(style, chunk)` pairs, using
  `_ANSI_RE` as the only source of truth about what is invisible.
- Fill lines against a running width budget; emit the active style at the start of
  each continuation line; exactly one reset per emitted line.
- `_visible_len()` stays the width oracle (1.2 makes it display-width aware).
- `break_long_words` parity: a single oversized word still breaks mid-word.

Acceptance: colour survives a wrap boundary; no `\x1b[0m\x1b[0m`; every line
`_visible_len(line) <= width`; existing colour tests untouched.

Tests: `test_embedded_ansi_survives_wrap`, `test_no_double_reset_at_wrap_boundary`,
`test_wrap_budget_ignores_escape_bytes`.

### 1.2 Code points treated as columns — **bug**

`head_indent` and `_visible_len()` count code points. With a fullwidth icon the head
line is wider than its own budget and continuations sit one column left of the head
text (measured: 32 code points = 33 columns with `error_icon = "❌"`).

Fix: `_disp_len()` = `_visible_len()` minus combining marks/zero-width chars, plus
`unicodedata.east_asian_width(c) in "WF"` counted as 2. Used for indent, budget and
the `avail` computation in `_emit()`.

Tests: `test_fullwidth_icon_keeps_columns_aligned`,
`test_combining_marks_do_not_add_width`.

### 1.3 Stream protocol is assumed — **bug**

`_render()` calls `stream.isatty()` unguarded, and `_term_width()` catches only
`OSError`. Both reproduced: a stream that has `write` and `fileno` but no `isatty`
raises `AttributeError: 'NoIsatty' object has no attribute 'isatty'`, and one that
has `write` and `isatty` but no `fileno` raises
`AttributeError: 'Minimal' object has no attribute 'fileno'` — from inside the error
reporter. An error printer must not raise.

Fix:

- `isatty` via `getattr(stream, "isatty", lambda: False)()`.
- widen the `_term_width()` except clause to `(OSError, ValueError, AttributeError)`.
- on `UnicodeEncodeError` from the final `stream.write()`, re-render once with ASCII
  icons (`×` → `x`, `!` stays) — covers legacy Windows code pages.

Tests: `test_stream_without_isatty_does_not_raise`,
`test_stream_without_fileno_does_not_raise`,
`test_unencodable_icon_falls_back_to_ascii`.

### 1.4 Empty message keeps a dangling separator — **bug (cosmetic)**

`nix_error("")` emits `'× Error – \n'` (trailing space).

Fix: when the visible body of the head is empty, render the label without the
separator, and skip the separator for whitespace-only bodies.

Tests: `test_empty_message_has_no_trailing_space`.

### 1.5 Caller indentation is not budgeted — **minor**

A message with leading spaces/tabs keeps them on continuation lines (14 columns for
a 4-space-indented line at width 40), so `avail` overestimates what fits.

Fix: subtract the leading whitespace run of each logical line from `avail`.

Test: `test_indented_message_stays_within_width`.

---

## M2 — API gaps (additive)

### 2.1 Nothing returns the rendered text — **highest leverage**

Today every call writes to `sys.stderr` and returns `None`, so the only way to test
output is to patch `sys.stderr` (and patching it from a pytest fixture is a trap:
capture swaps the object between phases, which is why the suite uses a
context-manager helper). It also rules out `logging`, files and string snapshots.

```python
nixlog.render_error(message, *causes, hint=None, wrap=None, color=None, width=None) -> str
nixlog.render_warning(message, *causes, hint=None, ...) -> str
nixlog.nix_error(message, *causes, hint=None, wrap=None, stream=None, color=None) -> None
```

- `stream=None` → `sys.stderr` (current behaviour, unchanged).
- `render_*` does not depend on a tty to be useful: `color=None` auto-detects from
  the stream, `True`/`False` override; `width=None` uses settings/terminal, an int
  is explicit.
- `nix_error` becomes `stream.write(render_error(...))` — one implementation, two
  entry points.
- Short aliases: `render_err`, `render_warn`.

Tests: golden-string tests replace most `stderr_to()` plumbing; add
`test_render_error_is_side_effect_free`.

### 2.2 No exception-native entry point — **biggest missing feature**

The library exists to print failures, so it should accept a failure.

```python
nixlog.render_exception(exc, *, causes=True, traceback=False, limit=None, max_causes=8) -> str
nixlog.err(exc_or_message, *causes, hint=None, ...)          # detects BaseException
nixlog.excepthook(type, value, tb, *, stream=None) -> None   # for sys.excepthook
```

- Walk `__cause__` then `__context__`, stop on cycles (seen-by-id set), cap depth at
  `max_causes`, mark truncated chains with a `+N more` cause.
- Head label falls back to `type(exc).__name__` when the message is empty, so
  `raise KeyError("token")` prints something useful instead of bare `token`.
- `traceback=True` appends `traceback.format_exception(...)` under a `Traceback –`
  block, honouring `wrap`; `limit` caps frames.
- `hint` stays manual — no guessing, no i18n table to maintain.

Tests: cycle test, depth cap, `test_err_accepts_exception`,
`test_excepthook_writes_once`.

### 2.3 Config is global, merge-only, and unscoped — **design gap**

Verified: `@nix_config` merges, so an empty class cannot restore defaults (now
locked in by `test_config_merges_and_does_not_reset`), and there is no reset — the
suite needs an `isolated_settings` fixture to stay honest, and any importing library
can be repainted by its dependencies. A class with a method is rejected as
`Unknown config options: helper`.

```python
nixlog.options() -> dict                    # copy of the effective settings
nixlog.reset(**only=None) -> None           # restore defaults (all, or a subset)
with nixlog.style(wrap=False, error_icon="!"): ...
@nixlog.style(...)                          # decorator form
```

- `nix_config` keeps working (global, permanent) and additionally accepts a mapping;
  callables and methods on the class are ignored instead of rejected, private and
  dunder attributes stay ignored.
- `style()` snapshots and restores settings, including on exception — this is what
  makes `--json`, `-q` and `--no-color` switches safe inside one process.
- Thread safety: keep settings in a `contextvars.ContextVar` holding an immutable
  mapping, so a worker thread cannot repaint the main thread's output.

Tests: `test_style_restores_on_exception`, `test_reset_restores_defaults`,
`test_config_ignores_methods`, `test_settings_are_context_local`.

### 2.4 `warn` cannot carry causes — **asymmetry**

`nix_warning(message, *, hint, wrap)` vs `nix_error(message, *causes, ...)`.

Fix: `nix_warning(message, *causes, hint=None, wrap=None, stream=None)`; the plain
branch keeps `More:` lines. Positional causes become legal, so drop
`test_alias_warn_rejects_positional_causes` when this lands.

### 2.5 No types, no docstrings on the public API

`_core.py` has zero docstrings and 24 unannotated parameters (`ruff --select ALL`).

- Annotate the public surface, add `src/nixlog/py.typed`, ship it via
  `[tool.setuptools.package-data]`.
- `from __future__ import annotations` keeps the 3.9 floor.
- Docstrings: signature plus a one-line render example per public function.

### 2.6 Colour capability is assumed

`38;2` truecolor and `38;5` codes are emitted unconditionally once the stream is a
tty, and there is no Windows VT-mode probe.

- `_color_support()` → `"none" | "16" | "256" | "truecolor"` from `NO_COLOR`,
  `FORCE_COLOR`, `CLICOLOR`/`CLICOLOR_FORCE`, `COLORTERM`, `TERM`, plus a guarded
  `ctypes.windll.kernel32` virtual-terminal probe on Windows (no new dependency).
- Add a downgrade path (`line_color_256` / `line_color_16`, or an SGR table) so a
  `TERM=xterm` user gets bold/dim instead of raw codes.
- Add `plain_icons = False`: when true, the non-tty branch keeps `×` / `!`.

---

## M3 — release hygiene

1. **CI** (`.github/workflows/ci.yml`): pytest on 3.9–3.13 × ubuntu/macos/windows,
   `ruff check`, `mypy src`, `python -m build` + `twine check dist/*`. The 3.9 floor
   is currently only parser-verified (`ast` with `feature_version=(3, 9)`), never
   executed on a real 3.9 interpreter.
2. **Lint**: `ruff check src tests` is clean after M0 (was `RUF022` + `I001`).
3. **README examples from code**: the render blocks were verified by hand once, and
   one of them was wrong; add `tests/test_readme_examples.py` (or `make examples`)
   that regenerates them from `render_*`, so docs cannot drift again.
4. **CHANGELOG.md** + tag: M1 alone → `v0.1.1`, M2 → `v0.2.0`.
5. **PyPI**: `nixlog` was free on 2026-12-26 (`pypi.org/pypi/nixlog/json` → 404,
   while `nix` → 200). Reserve the name, prefer trusted publishing over an API token,
   and keep the `pip install git+https://…` line in the README as the fallback.
6. Keep zero runtime dependencies — every item above is stdlib-only.

## Explicit non-goals

- No `logging.Handler`, no `click`/`typer` integration, no `rich`-style traceback
  pretty-printing (2.2 only appends stdlib formatting).
- No async API, no config file or env-var overrides of style values.
- No top-level `nix` module name (taken on PyPI, too generic an import to own).

## Open questions

1. Keep the `err` / `warn` / `config` aliases in `__all__` as first-class names, or
   treat them as sugar and hide them from the docs?
2. Should `render_exception()` always name the exception type in the head
   (`× KeyError – token`), or only when the message is empty?
3. Ship M1 as `0.1.1` before starting M2, or fold everything into one `0.2.0`?

## Suggested order

`1.1 → 1.3 → 2.1 → 2.2 → 1.2 → 1.4 → 2.3 → 2.5 → 1.5 → 2.4 → 2.6 → M3`

`2.1` comes early because every test written before it needs `stderr` plumbing that
it then deletes. `1.1` and `1.3` are the only user-visible defects, so they ship in
`0.1.1`.
