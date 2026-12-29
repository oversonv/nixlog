import contextlib
import io
import sys

import pytest

import nixlog
from nixlog import _core, nix_config, nix_error, nix_warning


class TTY(io.StringIO):
    """StringIO that pretends to be a terminal (fileno() raises OSError)."""

    def isatty(self):
        return True


@contextlib.contextmanager
def stderr_to(stream):
    saved = sys.stderr
    sys.stderr = stream
    try:
        yield
    finally:
        sys.stderr = saved


def render_to(func, *args, **kwargs):
    """Call func against a fake tty and return what it wrote."""
    buf = TTY()
    with stderr_to(buf):
        func(*args, **kwargs)
    return buf.getvalue()


def visible(out):
    return _core._ANSI_RE.sub("", out)


@pytest.fixture(autouse=True)
def isolated_settings():
    saved = dict(_core._settings)
    yield
    _core._settings.clear()
    _core._settings.update(saved)


@pytest.fixture
def color_env(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("COLORTERM", raising=False)
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.delenv("CLICOLOR_FORCE", raising=False)
    monkeypatch.delenv("CLICOLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm-256color")


def test_error_plain(capsys):
    nix_error("cannot open file")
    assert capsys.readouterr().err == "Error: cannot open file\n"


def test_causes_plain(capsys):
    nix_error("install failed", "no such channel", "network unreachable")
    assert capsys.readouterr().err == (
        "Error: install failed\n"
        "More: no such channel\n"
        "More: network unreachable\n"
    )


def test_hint_plain(capsys):
    nix_error("bad flag", hint="run `nixlog --help`")
    assert capsys.readouterr().err == "Error: bad flag\nhint – run `nixlog --help`\n"


def test_empty_hint_is_omitted(capsys):
    nix_error("boom", hint="")
    assert capsys.readouterr().err == "Error: boom\n"


def test_multiline_message_is_indented_plain(capsys):
    nix_error("first\nsecond")
    assert capsys.readouterr().err == "Error: first\n       second\n"


def test_warning_plain(capsys):
    nix_warning("deprecated")
    assert capsys.readouterr().err == "Warning: deprecated\n"


def test_non_string_arguments_are_rendered(capsys):
    nix_error(404, None)
    assert capsys.readouterr().err == "Error: 404\nMore: None\n"


def test_tty_head_and_cause(color_env):
    out = render_to(nix_error, "cannot open file", "permission denied",
                    hint="chmod +r the file")
    text = visible(out)
    assert "Error: cannot open file" in text
    assert "    More: permission denied" in text
    assert "hint – chmod +r the file" in text
    assert "\x1b[" in out


def test_tty_warning_label(color_env):
    assert "Warning: careful" in visible(render_to(nix_warning, "careful"))


def test_tty_respects_no_color(color_env, monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    out = render_to(nix_error, "cannot open file")
    assert "\x1b[" not in out
    assert "Error" in out


def test_tty_dumb_terminal_has_no_color(color_env, monkeypatch):
    monkeypatch.setenv("TERM", "dumb")
    assert "\x1b[" not in render_to(nix_error, "cannot open file")


def test_tty_wraps_to_terminal_width(color_env, monkeypatch):
    monkeypatch.setattr(_core, "_term_width", lambda stream: 40)
    out = render_to(nix_error, "word " * 20)
    for line in out.splitlines():
        assert _core._visible_len(line) <= 40


def test_wrap_disabled_keeps_long_line(color_env, monkeypatch):
    monkeypatch.setattr(_core, "_term_width", lambda stream: 20)
    long_line = "x" * 60
    assert long_line in render_to(nix_error, long_line, wrap=False)


def test_tab_is_expanded(color_env):
    assert "a    b" in render_to(nix_error, "a\tb")


def test_non_tty_stream_writes_plain():
    buf = io.StringIO()
    with stderr_to(buf):
        nix_error("boom", "detail", hint="try again")
    assert buf.getvalue() == "Error: boom\nMore: detail\nhint – try again\n"


def test_config_applies(capsys):
    @nix_config
    class Cfg:
        error_title = "Fail"
        separator = ": "

    nix_error("boom")
    assert capsys.readouterr().err == "Fail: boom\n"


def test_config_rejects_unknown_option():
    with pytest.raises(ValueError, match="Unknown config options: nope"):

        @nix_config
        class Cfg:
            nope = True


def test_config_rejects_before_mutating(capsys):
    with pytest.raises(ValueError):

        @nix_config
        class Cfg:
            error_title = "Fail"
            nope = True

    nix_error("boom")
    assert capsys.readouterr().err == "Error: boom\n"


def test_config_merges_without_reset():
    @nix_config
    class Cfg:
        wrap = False

    @nix_config
    class Empty:
        pass

    assert _core._settings["wrap"] is False


def test_public_api():
    assert _core.__all__ == [
        "excepthook", "nix_config", "nix_error", "nix_warning", "options",
        "render_error", "render_exception", "render_warning", "reset", "style",
    ]
    assert nixlog.__all__ == [
        "config", "err", "excepthook", "nix_config", "nix_error", "nix_warning",
        "options", "render_err", "render_error", "render_exception", "render_warn",
        "render_warning", "reset", "style", "warn",
    ]
    assert not hasattr(nixlog, "nix")


def test_short_aliases_are_the_same_objects():
    assert nixlog.err is nixlog.nix_error
    assert nixlog.warn is nixlog.nix_warning
    assert nixlog.config is nixlog.nix_config


def test_alias_err_renders(color_env):
    out = render_to(nixlog.err, "cannot open file", "permission denied",
                    hint="chmod +r the file")
    text = visible(out)
    assert "Error: cannot open file" in text
    assert "    More: permission denied" in text
    assert "hint – chmod +r the file" in text


def test_alias_warn_renders(color_env):
    assert "Warning: careful" in visible(render_to(nixlog.warn, "careful"))


def test_alias_config_applies_to_both_spellings(capsys):
    @nixlog.config
    class Cfg:
        error_title = "Fatal"
        warning_title = "Heads up"

    nixlog.err("boom")
    nix_warning("careful")
    nixlog.warn("again")
    assert capsys.readouterr().err == (
        "Fatal: boom\nHeads up: careful\nHeads up: again\n"
    )


def test_import_nixlog_and_use_package_name(capsys):
    import nixlog

    nixlog.err("boom", "detail")
    nixlog.warn("careful")
    assert capsys.readouterr().err == "Error: boom\nMore: detail\nWarning: careful\n"


def test_custom_separator_is_used_for_cause_and_hint_width(color_env, monkeypatch):
    @nix_config
    class Cfg:
        separator = " => "

    monkeypatch.setattr(_core, "_term_width", lambda stream: 32)
    out = render_to(nix_error, "head", "a cause with several words",
                    hint="a hint with several words")
    text = visible(out)
    assert "    More => a cause" in text
    assert "hint – a hint" in text
    for line in out.splitlines():
        assert _core._visible_len(line) <= 32


def test_wrap_does_not_break_long_words(color_env, monkeypatch):
    monkeypatch.setattr(_core, "_term_width", lambda stream: 20)
    token = "https://example.test/" + "path" * 20
    out = visible(render_to(nix_error, token))
    assert token in out


def test_reset_restores_defaults(capsys):
    @nix_config
    class Cfg:
        error_title = "Failure"
        separator = " => "
        wrap = False

    nixlog.reset()
    nix_error("boom")
    assert capsys.readouterr().err == "Error: boom\n"
    assert _core._settings == _core._defaults


def test_reset_is_public():
    assert nixlog.reset is _core.reset
    assert "reset" in nixlog.__all__
    assert "reset" in _core.__all__


def test_render_error_is_side_effect_free():
    stream = io.StringIO()
    result = nixlog.render_error("boom", stream=stream, color=False)
    assert result == "Error: boom\n"
    assert stream.getvalue() == ""


def test_render_error_accepts_explicit_width_and_color(monkeypatch):
    stream = TTY()
    result = nixlog.render_error("one two three four", stream=stream,
                                 color=False, width=18)
    assert "\033[" not in result
    assert len(result.splitlines()) > 1
    assert all(len(line) <= 18 for line in result.splitlines())


def test_render_warning_accepts_causes():
    result = nixlog.render_warning("careful", "detail", color=False)
    assert result == "Warning: careful\nMore: detail\n"


def test_render_exception_includes_exception_causes():
    try:
        try:
            raise ValueError("root cause")
        except ValueError as cause:
            raise RuntimeError("operation failed") from cause
    except RuntimeError as error:
        result = nixlog.render_exception(error, color=False)
    assert result == "Error: operation failed\nMore: root cause\n"


def test_render_exception_caps_causes_and_stops_cycles():
    first = RuntimeError("first")
    second = RuntimeError("second")
    first.__cause__ = second
    second.__cause__ = first
    result = nixlog.render_exception(first, max_causes=4, color=False)
    assert result == "Error: first\nMore: second\n"


def test_err_accepts_exception():
    error = ValueError("bad input")
    assert nixlog.render_error(error, color=False) == "Error: bad input\n"


def test_excepthook_writes_once():
    stream = io.StringIO()
    try:
        raise ValueError("bad input")
    except ValueError as error:
        nixlog.excepthook(type(error), error, error.__traceback__, stream=stream,
                          color=False)
    head_lines = sum(
        line == "Error: bad input" for line in stream.getvalue().splitlines()
    )
    assert head_lines == 1
    assert "Traceback" in stream.getvalue()


def test_config_accepts_mapping_and_ignores_methods():
    @nix_config
    class Cfg:
        error_title = "Failure"
        def helper(self):
            return None

    nix_config({"warning_title": "Notice"})
    assert _core.options()["error_title"] == "Failure"
    assert _core.options()["warning_title"] == "Notice"


def test_reset_can_restore_only_selected_options():
    nix_config({"error_title": "Failure", "warning_title": "Notice"})
    nixlog.reset(only="error_title")
    assert _core.options()["error_title"] == "Error"
    assert _core.options()["warning_title"] == "Notice"


def test_style_restores_options_after_exception():
    before = _core.options()
    with pytest.raises(RuntimeError):
        with nixlog.style(error_title="Failure"):
            assert _core.options()["error_title"] == "Failure"
            raise RuntimeError("stop")
    assert _core.options() == before


def test_style_works_as_decorator():
    @nixlog.style(error_title="Failure")
    def message():
        return nixlog.render_error("boom", color=False)

    assert message() == "Failure: boom\n"
    assert _core.options()["error_title"] == "Error"


def test_style_settings_are_context_local():
    with nixlog.style(error_title="Child"):
        context = __import__("contextvars").copy_context()
    assert context.run(_core.options)["error_title"] == "Child"
    assert _core.options()["error_title"] == "Error"


def test_warning_positional_causes_render_in_both_modes(capsys):
    nixlog.warn("careful", "detail")
    assert capsys.readouterr().err == "Warning: careful\nMore: detail\n"
    result = nixlog.render_warning("careful", "detail", color=False)
    assert "More: detail" in result


def test_color_support_respects_environment(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.delenv("CLICOLOR_FORCE", raising=False)
    monkeypatch.delenv("COLORTERM", raising=False)
    monkeypatch.delenv("CLICOLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm-256color")
    assert _core._color_support(TTY()) == "256"
    monkeypatch.setenv("COLORTERM", "truecolor")
    assert _core._color_support(TTY()) == "truecolor"
    monkeypatch.setenv("NO_COLOR", "1")
    assert _core._color_support(TTY()) == "none"


def test_unencodable_hint_separator_retries_with_ascii():
    class AsciiStream:
        def __init__(self):
            self.output = ""
        def isatty(self):
            return False
        def write(self, text):
            if "–" in text:
                raise UnicodeEncodeError("ascii", text, 0, 1, "not ascii")
            self.output += text

    stream = AsciiStream()
    nixlog.nix_error("boom", hint="try again", stream=stream, color=False)
    assert stream.output == "Error: boom\nhint - try again\n"


class NoIsattyStream(io.StringIO):
    isatty = None


class NoFilenoStream(io.StringIO):
    fileno = None
    def isatty(self):
        return True


def test_ansi_escape_bytes_do_not_reduce_wrap_budget(color_env, monkeypatch):
    monkeypatch.setattr(_core, "_term_width", lambda stream: 24)
    message = "before \033[31mred words continue\033[0m after"
    out = visible(render_to(nix_error, message))
    assert out.splitlines()[0] == "Error: before red words"
    assert all(len(line) <= 24 for line in out.splitlines())


def test_embedded_ansi_is_balanced_after_wrapping(color_env, monkeypatch):
    monkeypatch.setattr(_core, "_term_width", lambda stream: 24)
    out = render_to(nix_error, "\033[31mred words keep wrapping\033[0m")
    assert "\033[0m\033[0m" not in out
    assert all(line.endswith("\033[0m") for line in out.splitlines())


def test_fullwidth_title_alignment_uses_display_columns(color_env, monkeypatch):
    nix_config({"error_title": "界"})
    monkeypatch.setattr(_core, "_term_width", lambda stream: 24)
    output = visible(render_to(nix_error, "many words to wrap across lines"))
    continuation = next(line for line in output.splitlines() if line.startswith(" "))
    assert len(continuation) - len(continuation.lstrip()) == 4


def test_stream_without_isatty_uses_plain_output():
    stream = NoIsattyStream()
    nix_error("boom", stream=stream)
    assert stream.getvalue() == "Error: boom\n"


def test_stream_without_fileno_uses_fallback_width(color_env):
    stream = NoFilenoStream()
    nix_error("boom", stream=stream, width=20)
    assert "Error" in stream.getvalue()


def test_empty_message_has_no_dangling_separator(capsys, color_env):
    nix_error("")
    assert capsys.readouterr().err == "Error\n"
    assert visible(render_to(nix_error, "")).strip() == "Error"


def test_indented_wrapping_accounts_for_caller_indent(color_env, monkeypatch):
    monkeypatch.setattr(_core, "_term_width", lambda stream: 28)
    out = visible(render_to(nix_error, "    words continue across the line"))
    assert all(len(line) <= 28 for line in out.splitlines())
    assert all(line.startswith(" " * 7 + "    ") for line in out.splitlines()[1:])


def test_exception_truncation_marks_remaining_causes():
    first = RuntimeError("first")
    second = RuntimeError("second")
    third = RuntimeError("third")
    first.__cause__ = second
    second.__cause__ = third
    result = nixlog.render_exception(first, max_causes=1, color=False)
    assert result == "Error: first\nMore: second\nMore: +1 more\n"


def test_exception_without_message_uses_type_name():
    assert nixlog.render_exception(KeyError(), color=False) == "Error: KeyError\n"


def test_empty_whitespace_message_has_no_plain_separator(capsys):
    nix_error("   ")
    assert capsys.readouterr().err == "Error\n"


def test_combining_characters_do_not_take_extra_columns(color_env, monkeypatch):
    monkeypatch.setattr(_core, "_term_width", lambda stream: 20)
    out = visible(render_to(nix_error, "e\u0301 words fit here"))
    assert all(_core._visible_len(line) <= 20 for line in out.splitlines())


def test_oversized_words_remain_unbroken(color_env, monkeypatch):
    monkeypatch.setattr(_core, "_term_width", lambda stream: 18)
    token = "https://example.test/" + "path" * 10
    result = visible(render_to(nix_error, token))
    assert token in result


def test_color_true_forces_color_on_non_tty(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    result = nixlog.render_error("boom", stream=io.StringIO(), color=True)
    assert "\033[" in result


def test_rendering_honors_force_color_on_non_tty(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("FORCE_COLOR", "1")
    result = nixlog.render_error("boom", stream=io.StringIO())
    assert "\033[" in result


def test_context_style_can_be_reused_by_decorated_function():
    @nixlog.style(error_title="Failure")
    def message():
        return nixlog.render_error("boom", color=False)

    assert message() == "Failure: boom\n"
    assert message() == "Failure: boom\n"


def test_package_ships_typing_marker():
    from pathlib import Path

    marker = Path(nixlog.__file__).with_name("py.typed")
    assert marker.is_file()


def test_explicit_color_overrides_unknown_terminal_capability(monkeypatch):
    monkeypatch.setenv("TERM", "dumb")
    monkeypatch.delenv("NO_COLOR", raising=False)
    result = nixlog.render_error("boom", stream=io.StringIO(), color=True)
    assert "\033[" in result


def test_config_ignores_static_and_class_methods():
    @nix_config
    class Cfg:
        warning_title = "Notice"
        @staticmethod
        def helper():
            return None
        @classmethod
        def create(cls):
            return cls

    assert _core.options()["warning_title"] == "Notice"


def test_plain_render_wraps_when_width_is_explicit():
    result = nixlog.render_error("one two three four", color=False, width=18)
    assert result.splitlines() == ["Error: one two", "       three four"]


def test_render_exception_wraps_traceback_lines_when_requested():
    try:
        raise ValueError("bad")
    except ValueError as error:
        result = nixlog.render_exception(error, traceback=True, color=False, width=32)
    trace = result.split("Traceback –\n", 1)[1]
    assert trace.splitlines()[0] != "Traceback (most recent call last):"


def test_ansi_only_whitespace_message_has_no_separator(color_env):
    output = visible(render_to(nix_error, "   \033[31m \033[0m"))
    assert output.strip() == "Error"


def test_active_ansi_style_reopens_on_continuation(color_env, monkeypatch):
    monkeypatch.setattr(_core, "_term_width", lambda stream: 24)
    output = render_to(nix_error, "\033[31mred words keep wrapping\033[0m")
    continuations = output.splitlines()[1:]
    assert continuations
    assert all("\033[31m" in line for line in continuations)


def test_terminal_whitespace_only_message_has_no_trailing_spaces(color_env):
    output = visible(render_to(nix_error, "   "))
    assert output == "Error\n"


def test_windows_color_probe_uses_supplied_stream_handle(monkeypatch):
    import ctypes
    import types

    handles = []

    class Kernel:
        def GetConsoleMode(self, handle, mode):
            handles.append(handle)
            mode._obj.value = 0
            return 1

        def SetConsoleMode(self, handle, mode):
            return 1

    fake_ctypes = types.SimpleNamespace(
        windll=types.SimpleNamespace(kernel32=Kernel()),
        c_uint=ctypes.c_uint,
        byref=ctypes.byref,
    )
    monkeypatch.setitem(sys.modules, "ctypes", fake_ctypes)
    fake_msvcrt = types.SimpleNamespace(get_osfhandle=lambda fd: fd + 100)
    monkeypatch.setitem(sys.modules, "msvcrt", fake_msvcrt)
    monkeypatch.setattr(_core.os, "name", "nt")
    monkeypatch.setenv("TERM", "xterm")
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("COLORTERM", raising=False)
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.delenv("CLICOLOR_FORCE", raising=False)
    monkeypatch.delenv("CLICOLOR", raising=False)

    class Stream(TTY):
        def fileno(self):
            return 7

    assert _core._color_support(Stream()) == "16"
    assert handles == [107]


def test_removed_icon_option_is_rejected():
    with pytest.raises(ValueError, match="Unknown config options: error_icon"):
        nix_config({"error_icon": "x"})


def test_sky_blue_hint_downgrades_to_bright_cyan(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("COLORTERM", raising=False)
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.delenv("CLICOLOR_FORCE", raising=False)
    monkeypatch.delenv("CLICOLOR", raising=False)
    monkeypatch.setattr(_core.os, "name", "posix")
    monkeypatch.setenv("TERM", "xterm")
    output = render_to(nix_error, "bad", hint="try again")
    assert "\033[96m" in output
    assert "\033[1m" in output


def test_next_release_version_is_0_3_0():
    assert nixlog.__version__ == "0.3.0"


def test_options_returns_a_detached_copy():
    current = nixlog.options()
    current["error_title"] = "Changed"
    assert nixlog.render_error("boom", color=False) == "Error: boom\n"


def test_empty_sgr_reset_does_not_reopen_previous_style(color_env, monkeypatch):
    monkeypatch.setattr(_core, "_term_width", lambda stream: 20)
    output = render_to(nix_error, "\033[31mred\033[m plain words here")
    assert len(output.splitlines()) > 1
    assert "\033[31m" not in output.splitlines()[-1]
