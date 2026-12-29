import os
import re
import sys
import textwrap

__all__ = ["nix_config", "nix_error", "nix_warning", "reset"]

_reset = "\033[0m"

_defaults = {
    "line_color": "\033[38;2;200;200;200m",
    "text_color": "\033[38;2;200;200;200m",
    "separator": " – ",
    "error_color": "\033[38;5;26m\033[1m",
    "error_icon": "×",
    "error_title": "Error",
    "warning_color": "\033[1;38;5;67m",
    "warning_icon": "!",
    "warning_title": "Warning",
    "hint_color": "\033[38;5;51m\033[1m",
    "wrap": True,
}

_settings = _defaults.copy()

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def nix_config(cls):
    global _settings
    options = {k: v for k, v in vars(cls).items() if not k.startswith("_")}
    unknown = options.keys() - _defaults.keys()
    if unknown:
        raise ValueError(f"Unknown config options: {', '.join(sorted(unknown))}")
    _settings = {**_settings, **options}
    return cls


def reset():
    global _settings
    _settings = _defaults.copy()


def _should_colorize():
    if "NO_COLOR" in os.environ:
        return False
    return os.environ.get("TERM") != "dumb"


def _term_width(stream):
    try:
        cols = os.get_terminal_size(stream.fileno()).columns
    except OSError:
        cols = 80
    return cols if cols > 0 else 80


def _visible_len(s):
    s = _ANSI_RE.sub("", s)
    s = s.replace("\t", "    ")
    return len(s)


def _emit(out, prefix, text, width, style_first, style_cont, wrap):
    text = text.replace("\t", "    ")
    if not wrap:
        bodies = text.splitlines() or [""]
        out.append(style_first(bodies[0]))
        for body in bodies[1:]:
            out.append(style_cont(body))
        return

    avail = max(width - 1 - _visible_len(prefix), 2)
    bodies = []
    for logical in text.splitlines() or [""]:
        bodies.extend(
            textwrap.wrap(
                logical,
                avail,
                break_long_words=False,
                break_on_hyphens=False,
            )
            or [""]
        )
    out.append(style_first(bodies[0]))
    for body in bodies[1:]:
        out.append(style_cont(body))


def _render(kind, message, causes, stream, hint=None, wrap=None):
    message = str(message)
    causes = tuple(str(c) for c in causes)
    if hint is not None:
        hint = str(hint)

    title = _settings[f"{kind}_title"]
    separator = _settings["separator"]
    wrap = _settings["wrap"] if wrap is None else wrap

    if not stream.isatty():
        def _plain(prefix, value):
            parts = value.splitlines() or [""]
            indent = " " * len(prefix)
            return [f"{prefix}{parts[0]}", *(f"{indent}{p}" for p in parts[1:])]

        lines = _plain(f"{title}: ", message)
        for item in causes:
            lines += _plain("More: ", item)
        if hint:
            lines += _plain("hint: ", hint)
        stream.write("\n".join(lines) + "\n")
        return

    colorized = _should_colorize()
    line = _settings["line_color"] if colorized else ""
    text = _settings["text_color"] if colorized else ""
    accent = _settings[f"{kind}_color"] if colorized else ""
    hint_color = _settings["hint_color"] if colorized else ""
    reset = _reset if colorized else ""

    icon = _settings[f"{kind}_icon"]
    width = _term_width(stream)

    out = []

    head_prefix = f"{icon} {title}{separator}"
    head_indent = " " * len(head_prefix)
    _emit(
        out, head_prefix, message, width,
        lambda b: f"{line}{icon} {accent}{title}{reset}{text}{separator}{b}{reset}",
        lambda b: f"{text}{head_indent}{b}{reset}",
        wrap,
    )

    cause_prefix = f"    More{separator}"
    cause_indent = " " * len(cause_prefix)
    for item in causes:
        _emit(
            out, cause_prefix, item, width,
            lambda b: f"{line}    {accent}More{reset}{text}{separator}{b}{reset}",
            lambda b: f"{text}{cause_indent}{b}{reset}",
            wrap,
        )

    if hint:
        out.append("")
        hint_prefix = f"hint{separator}"
        hint_indent = " " * len(hint_prefix)
        _emit(
            out, hint_prefix, hint, width,
            lambda b: f"{hint_color}hint{reset}{text}{separator}{b}{reset}",
            lambda b: f"{text}{hint_indent}{b}{reset}",
            wrap,
        )

    stream.write("\n".join(out) + "\n")


def nix_error(message, *causes, hint=None, wrap=None):
    _render("error", message, causes, sys.stderr, hint=hint, wrap=wrap)


def nix_warning(message, *, hint=None, wrap=None):
    _render("warning", message, (), sys.stderr, hint=hint, wrap=wrap)
