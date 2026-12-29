# Changelog

## 0.3.0 — 2026-12-29

- Remove icons from output and configuration. Use colon separators for errors,
  warnings and causes; keep the hint separator as an en dash.
- Style the hint label in bold sky blue.
- Add side-effect-free render functions, exception helpers and warning causes.
- Add scoped and context-local configuration, partial reset and settings inspection.
- Improve ANSI-aware wrapping, display-width alignment and stream fallbacks.
- Add typed metadata, CI checks, README example tests and a changelog.

## 0.2.0 — 2026-12-29

- Use `More` for cause labels in terminal and plain output.
- Respect the configured separator when wrapping cause lines.
- Keep long words such as paths and URLs intact during wrapping.
- Add `reset()` to restore default settings.
