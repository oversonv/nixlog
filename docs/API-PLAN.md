# nixlog — API and renderer plan

This plan records the v0.1.0 review findings and their implementation. The
renderer, additive APIs and maintenance checks are implemented in v0.3.0, after
v0.2.0.

Compatibility rule: `nix_error`, `nix_warning` and `nix_config` retain their
existing calls. Added keyword arguments and warning causes are backward compatible.
The never-released `nixlog.nix` facade remains removed.

---

## M0 — single import name (done)

- The package import is `nixlog`; there is no top-level `nix` module.
- `nixlog.err`, `nixlog.warn` and `nixlog.config` are aliases of the `nix_*`
  functions.
- README examples use `import nixlog` and the `nixlog` name.

## M1 — renderer correctness (implemented)

- ANSI sequences do not count toward wrapping width; active styles continue across
  wrapped lines without doubled trailing resets.
- Display width accounts for combining marks and wide/fullwidth characters.
- Missing or failing `isatty()` and `fileno()` methods use plain output or fallback
  width. An unencodable hint separator retries with an ASCII hyphen.
- Empty and whitespace-only heads omit a dangling separator.
- Caller indentation is included in wrapping budgets.
- Causes use the `More` label in terminal output and `More:` in plain output.
- Cause widths and indentation use the configured separator; hints use an en dash.
- Long words such as paths and URLs stay intact and can extend beyond the width.

## M2 — API additions (implemented)

### Rendering and exception helpers

- `render_error()` and `render_warning()` return text without writing.
- Both accept explicit `stream`, `color` and `width`; writer functions support the
  same overrides.
- Warnings accept positional causes.
- `render_exception()` follows causes and contexts, stops on cycles, limits cause
  depth, marks omitted causes and optionally includes standard tracebacks.
- `nix_error()` accepts exceptions; `excepthook()` is compatible with
  `sys.excepthook`.
- `render_err` and `render_warn` are aliases.

### Configuration

- `nix_config` accepts classes and mappings, ignores private names and methods, and
  keeps its permanent merge behaviour.
- `options()` returns a copy of the active settings.
- `reset()` restores all defaults or selected options.
- `style()` scopes settings as a context manager or decorator and uses
  context-local state.

### Types and terminal support

- Public APIs are annotated and documented; `py.typed` is included in package data.
- Colour detection uses `NO_COLOR`, `FORCE_COLOR`, `CLICOLOR`, `CLICOLOR_FORCE`,
  `COLORTERM` and `TERM`, with a guarded Windows VT check.
- Colours downgrade to the terminal's reported capability.

## M3 — release and maintenance

- v0.2.0 was released on GitHub with wheel and sdist and no runtime dependencies.
- v0.3.0 includes the renderer, API, docs and maintenance changes in this plan.
- CI covers Python 3.9 through 3.14 on Linux, macOS and Windows. It runs pytest,
  Ruff, mypy, build and Twine checks.
- Development tools are optional dependencies; runtime dependencies remain empty.
- README Python examples run in tests and their rendered output is checked.
- `CHANGELOG.md` records release changes.

Before a future PyPI release, verify name availability and publishing setup. PyPI
publishing is not part of this plan's GitHub release.

## Explicit non-goals

- No `logging.Handler`, `click` or `typer` integration.
- Tracebacks use the standard library formatter, without rich styling.
- No async API, config file or environment-variable overrides for style values.
- No top-level `nix` module name.

## Release verification

Run the full test suite, build wheel and sdist, install the wheel in a clean
environment, then publish the versioned GitHub release with both artifacts.
