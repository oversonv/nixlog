from __future__ import annotations

import contextvars
import importlib
import os
import re
import sys
import traceback as traceback_module
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from contextlib import ContextDecorator
from types import MappingProxyType, TracebackType
from typing import Any, Literal

__all__ = [
    "excepthook",
    "nix_config",
    "nix_error",
    "nix_warning",
    "options",
    "render_error",
    "render_exception",
    "render_warning",
    "reset",
    "style",
]

_reset = "\033[0m"
_defaults: dict[str, Any] = {
    "text_color": "\033[38;2;200;200;200m",
    "separator": ": ",
    "error_color": "\033[38;5;26m\033[1m",
    "error_title": "Error",
    "warning_color": "\033[1;38;5;67m",
    "warning_title": "Warning",
    "hint_color": "\033[38;5;117m\033[1m",
    "wrap": True,
}
_settings = _defaults.copy()
_context_settings: contextvars.ContextVar[Mapping[str, Any] | None] = (
    contextvars.ContextVar("nixlog_settings", default=None)
)
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
_ANSI_TOKEN_RE = re.compile(r"\x1b\[[0-9;]*m|[^\x1b]+")


def _validate_options(options: Mapping[str, Any]) -> dict[str, Any]:
    unknown = options.keys() - _defaults.keys()
    if unknown:
        names = ", ".join(sorted(unknown))
        raise ValueError(f"Unknown config options: {names}")
    return dict(options)


def nix_config(config: type | Mapping[str, Any]) -> type | Mapping[str, Any]:
    """Merge config into global settings. Example: nix_config({"wrap": False})."""
    global _settings
    if isinstance(config, Mapping):
        values = {
            key: value
            for key, value in config.items()
            if not key.startswith("_")
        }
    else:
        values = {
            key: value
            for key, value in vars(config).items()
            if not key.startswith("_")
            and not callable(value)
            and not isinstance(value, (classmethod, property, staticmethod))
        }
    _settings = {**_settings, **_validate_options(values)}
    return config


def reset(only: str | Iterable[str] | None = None) -> None:
    """Restore defaults. Example: ``reset(only="wrap")``."""
    global _settings
    current = _context_settings.get()
    target = _settings if current is None else dict(current)
    if only is None:
        values = _defaults.copy()
    else:
        names = {only} if isinstance(only, str) else set(only)
        unknown = names - _defaults.keys()
        if unknown:
            raise ValueError(f"Unknown config options: {', '.join(sorted(unknown))}")
        values = dict(target)
        values.update({name: _defaults[name] for name in names})
    if current is None:
        _settings = values
    else:
        _context_settings.set(MappingProxyType(values))


def options() -> dict[str, Any]:
    """Return a settings copy. Example: ``options()["wrap"]``."""
    current = _context_settings.get()
    return dict(_settings if current is None else current)


class _Style(ContextDecorator):
    def __init__(self, values: Mapping[str, Any]) -> None:
        self._values = _validate_options(values)
        self._tokens: list[contextvars.Token] = []

    def _recreate_cm(self) -> _Style:
        return _Style(self._values)

    def __enter__(self) -> _Style:
        merged = {**options(), **self._values}
        self._tokens.append(_context_settings.set(MappingProxyType(merged)))
        return self

    def __exit__(self, *exc: object) -> Literal[False]:
        _context_settings.reset(self._tokens.pop())
        return False


def style(**values: Any) -> _Style:
    """Apply options temporarily. Example: ``with style(wrap=False): ...``."""
    return _Style(values)


def _isatty(stream: Any) -> bool:
    method = getattr(stream, "isatty", None)
    if not callable(method):
        return False
    try:
        return bool(method())
    except (OSError, TypeError, ValueError, AttributeError):
        return False


def _color_support(stream: Any) -> str:
    if "NO_COLOR" in os.environ:
        return "none"
    forced = os.environ.get("FORCE_COLOR")
    if forced is None:
        forced = os.environ.get("CLICOLOR_FORCE")
    if forced is not None:
        if forced == "0":
            return "none"
        if forced.isdigit() and int(forced) >= 3:
            return "truecolor"
        if forced.isdigit() and int(forced) == 2:
            return "256"
        return "16"
    if os.environ.get("CLICOLOR") == "0" or os.environ.get("TERM") == "dumb":
        return "none"
    if not _isatty(stream):
        return "none"
    color_term = os.environ.get("COLORTERM", "").lower()
    if "truecolor" in color_term or "24bit" in color_term:
        return "truecolor"
    term = os.environ.get("TERM", "")
    if "256color" in term:
        return "256"
    if os.name == "nt":
        try:
            import ctypes

            msvcrt = importlib.import_module("msvcrt")
            windll = getattr(ctypes, "windll", None)
            if windll is None:
                return "none"
            kernel32 = windll.kernel32
            handle = msvcrt.get_osfhandle(stream.fileno())
            mode = ctypes.c_uint()
            if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                if kernel32.SetConsoleMode(handle, mode.value | 0x0004):
                    return "16"
        except (AttributeError, OSError):
            return "none"
    return "16" if term else "none"


def _disp_len(value: str) -> int:
    visible = _ANSI_RE.sub("", value).replace("\t", "    ")
    width = 0
    for char in visible:
        category = unicodedata.category(char)
        if unicodedata.combining(char) or category in {"Mn", "Me", "Cf"}:
            continue
        width += 2 if unicodedata.east_asian_width(char) in {"W", "F"} else 1
    return width


def _visible_len(value: str) -> int:
    return _disp_len(value)


def _term_width(stream: Any) -> int:
    try:
        cols = os.get_terminal_size(stream.fileno()).columns
    except (OSError, ValueError, AttributeError, TypeError):
        cols = 80
    return cols if cols > 0 else 80


def _active_styles(styles: list[str], sequence: str) -> None:
    parameters = sequence[2:-1].split(";")
    if all(parameter in {"", "0"} for parameter in parameters):
        styles.clear()
        return
    if "0" in parameters:
        reset_index = len(parameters) - 1 - parameters[::-1].index("0")
        styles.clear()
        remaining = [
            parameter for parameter in parameters[reset_index + 1:] if parameter
        ]
        if remaining:
            styles.append(f"\033[{';'.join(remaining)}m")
        return
    styles.append(sequence)


def _wrap_ansi_line(line: str, width: int) -> list[str]:
    tokens: list[str] = []
    for match in _ANSI_TOKEN_RE.finditer(line):
        token = match.group()
        if _ANSI_RE.fullmatch(token):
            tokens.append(token)
        else:
            tokens.extend(re.findall(r"\s+|\S+", token))
    lines: list[str] = []
    current = ""
    current_width = 0
    pending_space = ""
    active: list[str] = []
    for token in tokens:
        if _ANSI_RE.fullmatch(token):
            current += token
            _active_styles(active, token)
        elif token.isspace():
            if current_width:
                pending_space += token
        else:
            token_width = _disp_len(token)
            space_width = _disp_len(pending_space)
            if current_width and current_width + space_width + token_width > width:
                lines.append(current.rstrip())
                current = "".join(active)
                current_width = 0
                pending_space = ""
            elif current_width and pending_space:
                current += pending_space
                current_width += space_width
                pending_space = ""
            current += token
            current_width += token_width
    if current or not lines:
        lines.append(current.rstrip())
    return lines


def _emit(
    out: list[str],
    prefix: str,
    body: str,
    width: int,
    style_first: Callable[[str], str],
    style_cont: Callable[[str], str],
    wrap: bool,
) -> None:
    body = body.replace("\t", "    ")
    logical_lines = body.splitlines() or [""]
    if not wrap:
        out.append(style_first(logical_lines[0]))
        out.extend(style_cont(line) for line in logical_lines[1:])
        return
    available = max(width - 1 - _disp_len(prefix), 2)
    wrapped: list[str] = []
    for logical in logical_lines:
        indentation = re.match(r"^ +", logical)
        indent = indentation.group() if indentation else ""
        content = logical[len(indent):]
        budget = max(available - _disp_len(indent), 2)
        wrapped.extend(indent + line for line in _wrap_ansi_line(content, budget))
    out.append(style_first(wrapped[0]))
    out.extend(style_cont(line) for line in wrapped[1:])


def _plain_lines(
    prefix: str,
    value: str,
    width: int | None = None,
    wrap: bool = False,
) -> list[str]:
    value = value if _ANSI_RE.sub("", value).strip() else ""
    parts = value.splitlines() or [""]
    indent = " " * _disp_len(prefix)
    if width is not None and wrap:
        expanded: list[str] = []
        for part in parts:
            leading = re.match(r"^ +", part)
            body_indent = leading.group() if leading else ""
            body = part[len(body_indent):]
            budget = max(width - _disp_len(prefix) - _disp_len(body_indent), 2)
            expanded.extend(
                body_indent + line for line in _wrap_ansi_line(body, budget)
            )
        parts = expanded
    return [f"{prefix}{parts[0]}", *(f"{indent}{part}" for part in parts[1:])]


def _format(
    kind: str,
    message: str,
    causes: tuple[str, ...],
    stream: Any,
    hint: str | None,
    wrap: bool | None,
    color: bool | None,
    width: int | None,
) -> str:
    settings = options()
    title = settings[f"{kind}_title"]
    separator = settings["separator"]
    hint_separator = " – "
    support = _color_support(stream)
    terminal = _isatty(stream) or color is True or support != "none"
    use_color = (support != "none") if color is None else color
    if not terminal:
        has_message = bool(_ANSI_RE.sub("", message).strip())
        prefix = f"{title}{separator}" if has_message else title
        should_wrap = settings["wrap"] if wrap is None else wrap
        lines = _plain_lines(prefix, message, width, should_wrap)
        for cause in causes:
            lines.extend(_plain_lines(f"More{separator}", cause, width, should_wrap))
        if hint:
            lines.extend(
                _plain_lines(f"hint{hint_separator}", hint, width, should_wrap)
            )
        return "\n".join(lines) + "\n"

    if use_color:
        support = _color_support(stream)
        if color is True and support == "none":
            support = "truecolor"
        text_color = _downgrade(settings["text_color"], support)
        accent = _downgrade(settings[f"{kind}_color"], support)
        hint_color = _downgrade(settings["hint_color"], support)
        reset_code = _reset
    else:
        text_color = accent = hint_color = reset_code = ""

    def finish(value: str) -> str:
        return "" if value.endswith(_reset) else reset_code

    chosen_width = width if width is not None else _term_width(stream)
    should_wrap = settings["wrap"] if wrap is None else wrap
    lines = []
    has_message = bool(_ANSI_RE.sub("", message).strip())
    head_separator = separator if has_message else ""
    head_prefix = f"{title}{head_separator}"
    head_indent = " " * _disp_len(head_prefix)
    head_body = message if has_message else ""
    _emit(
        lines,
        head_prefix,
        head_body,
        chosen_width,
        lambda value: (
            f"{accent}{title}{reset_code}{text_color}"
            f"{head_separator}{value}{finish(value)}"
        ),
        lambda value: f"{text_color}{head_indent}{value}{finish(value)}",
        should_wrap,
    )
    cause_prefix = f"    More{separator}"
    cause_indent = " " * _disp_len(cause_prefix)
    for cause in causes:
        _emit(
            lines,
            cause_prefix,
            cause,
            chosen_width,
            lambda value: (
                f"    {accent}More{reset_code}{text_color}"
                f"{separator}{value}{finish(value)}"
            ),
            lambda value: f"{text_color}{cause_indent}{value}{finish(value)}",
            should_wrap,
        )
    if hint:
        lines.append("")
        hint_prefix = f"hint{hint_separator}"
        hint_indent = " " * _disp_len(hint_prefix)
        _emit(
            lines,
            hint_prefix,
            hint,
            chosen_width,
            lambda value: (
                f"{hint_color}hint{reset_code}{text_color}"
                f"{hint_separator}{value}{finish(value)}"
            ),
            lambda value: f"{text_color}{hint_indent}{value}{finish(value)}",
            should_wrap,
        )
    return "\n".join(lines) + "\n"


def _downgrade(value: str, support: str) -> str:
    if support == "truecolor":
        return value
    if support == "256":
        return re.sub(r"38;2;\d+;\d+;\d+", "38;5;7", value)
    if support == "16":
        value = re.sub(r"38;2;\d+;\d+;\d+", "37", value)
        return re.sub(
            r"38;5;(\d+)",
            lambda match: "96" if match.group(1) == "117" else "37",
            value,
        )
    return ""


def _exception_parts(
    exc: BaseException, max_causes: int
) -> tuple[str, tuple[str, ...]]:
    head = str(exc) or type(exc).__name__
    all_causes: list[str] = []
    seen = {id(exc)}
    current = exc
    while True:
        cause = current.__cause__ or current.__context__
        if cause is None or id(cause) in seen:
            break
        seen.add(id(cause))
        all_causes.append(str(cause) or type(cause).__name__)
        current = cause
    count = max(0, max_causes)
    causes = all_causes[:count]
    if len(all_causes) > count:
        causes.append(f"+{len(all_causes) - count} more")
    return head, tuple(causes)


def render_error(
    message: object,
    *causes: object,
    hint: object | None = None,
    wrap: bool | None = None,
    stream: Any = None,
    color: bool | None = None,
    width: int | None = None,
) -> str:
    """Render without writing. Example: ``render_error("bad", color=False)``."""
    stream = sys.stderr if stream is None else stream
    if isinstance(message, BaseException):
        message_text, exception_causes = _exception_parts(message, 8)
        cause_text = (*exception_causes, *(str(cause) for cause in causes))
    else:
        message_text = str(message)
        cause_text = tuple(str(cause) for cause in causes)
    return _format(
        "error",
        message_text,
        cause_text,
        stream,
        None if hint is None else str(hint),
        wrap,
        color,
        width,
    )


def render_warning(
    message: object,
    *causes: object,
    hint: object | None = None,
    wrap: bool | None = None,
    stream: Any = None,
    color: bool | None = None,
    width: int | None = None,
) -> str:
    """Render without writing. Example: ``render_warning("old option")``."""
    stream = sys.stderr if stream is None else stream
    return _format(
        "warning",
        str(message),
        tuple(str(cause) for cause in causes),
        stream,
        None if hint is None else str(hint),
        wrap,
        color,
        width,
    )


def render_exception(
    exc: BaseException,
    *,
    causes: bool = True,
    traceback: bool = False,
    limit: int | None = None,
    max_causes: int = 8,
    stream: Any = None,
    color: bool | None = None,
    width: int | None = None,
    wrap: bool | None = None,
) -> str:
    """Render an exception. Example: ``render_exception(exc, traceback=True)``."""
    stream = sys.stderr if stream is None else stream
    head, chain = _exception_parts(exc, max(0, max_causes))
    rendered = _format(
        "error", head, chain if causes else (), stream, None, wrap, color, width
    )
    if traceback:
        frames = traceback_module.format_exception(
            type(exc), exc, exc.__traceback__, limit=limit
        )
        trace_lines = "".join(frames).rstrip().splitlines()
        settings = options()
        should_wrap = settings["wrap"] if wrap is None else wrap
        trace_width = width if width is not None else _term_width(stream)
        if should_wrap:
            wrapped: list[str] = []
            for line in trace_lines:
                indentation = re.match(r"^ +", line)
                indent = indentation.group() if indentation else ""
                budget = max(trace_width - _disp_len(indent), 2)
                wrapped.extend(
                    indent + piece
                    for piece in _wrap_ansi_line(line[len(indent):], budget)
                )
            trace_lines = wrapped
        rendered += "Traceback –\n" + "\n".join(trace_lines) + "\n"
    return rendered


def _write(stream: Any, rendered: str) -> None:
    try:
        stream.write(rendered)
    except UnicodeEncodeError:
        if "–" not in rendered:
            raise
        stream.write(rendered.replace("–", "-"))


def nix_error(
    message: object,
    *causes: object,
    hint: object | None = None,
    wrap: bool | None = None,
    stream: Any = None,
    color: bool | None = None,
    width: int | None = None,
) -> None:
    """Write an error. Example: ``nix_error("bad", "details")``."""
    output_stream = sys.stderr if stream is None else stream
    rendered = render_error(
        message,
        *causes,
        hint=hint,
        wrap=wrap,
        stream=output_stream,
        color=color,
        width=width,
    )
    _write(output_stream, rendered)


def nix_warning(
    message: object,
    *causes: object,
    hint: object | None = None,
    wrap: bool | None = None,
    stream: Any = None,
    color: bool | None = None,
    width: int | None = None,
) -> None:
    """Write a warning. Example: ``nix_warning("old", "use new")``."""
    output_stream = sys.stderr if stream is None else stream
    rendered = render_warning(
        message,
        *causes,
        hint=hint,
        wrap=wrap,
        stream=output_stream,
        color=color,
        width=width,
    )
    _write(output_stream, rendered)


def excepthook(
    exc_type: type[BaseException],
    value: BaseException,
    tb: TracebackType | None,
    *,
    stream: Any = None,
    color: bool | None = None,
) -> None:
    """Write an exception and traceback. Example: ``sys.excepthook = excepthook``."""
    output_stream = sys.stderr if stream is None else stream
    rendered = render_exception(value, stream=output_stream, color=color)
    frames = traceback_module.format_exception(exc_type, value, tb)
    rendered += f"Traceback –\n{''.join(frames)}"
    _write(output_stream, rendered)
