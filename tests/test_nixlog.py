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
    assert capsys.readouterr().err == "Error: bad flag\nhint: run `nixlog --help`\n"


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
    assert "× Error – cannot open file" in text
    assert "    More – permission denied" in text
    assert "hint – chmod +r the file" in text
    assert "\x1b[" in out


def test_tty_warning_icon(color_env):
    assert "! Warning – careful" in visible(render_to(nix_warning, "careful"))


def test_tty_respects_no_color(color_env, monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    out = render_to(nix_error, "cannot open file")
    assert "\x1b[" not in out
    assert "× Error" in out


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
    assert buf.getvalue() == "Error: boom\nMore: detail\nhint: try again\n"


def test_config_applies(capsys):
    @nix_config
    class Cfg:
        error_title = "Fail"
        error_icon = "X"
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


def test_config_merges_and_does_not_reset():
    @nix_config
    class Cfg:
        wrap = False

    @nix_config
    class Empty:
        pass

    # documented today only by this test: a later config never restores defaults
    assert _core._settings["wrap"] is False


def test_public_api():
    assert _core.__all__ == ["nix_config", "nix_error", "nix_warning", "reset"]
    assert nixlog.__all__ == [
        "config", "err", "nix_config", "nix_error", "nix_warning", "reset", "warn",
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
    assert "× Error – cannot open file" in text
    assert "    More – permission denied" in text
    assert "hint – chmod +r the file" in text


def test_alias_warn_renders(color_env):
    assert "! Warning – careful" in visible(render_to(nixlog.warn, "careful"))


def test_alias_warn_rejects_positional_causes():
    with pytest.raises(TypeError):
        nixlog.warn("careful", "not a cause")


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


def test_alias_config_icon_is_tty_only(color_env):
    # icons only reach the output on a tty; the plain fallback prints labels
    @nixlog.config
    class Cfg:
        warning_icon = "~"

    assert "~ Warning – careful" in visible(render_to(nixlog.warn, "careful"))


def test_import_nixlog_as_nix(capsys):
    import nixlog as nix

    nix.err("boom", "detail")
    nix.warn("careful")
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
    assert "hint => a hint" in text
    for line in out.splitlines():
        assert _core._visible_len(line) <= 32


def test_wrap_does_not_break_long_words(color_env, monkeypatch):
    monkeypatch.setattr(_core, "_term_width", lambda stream: 20)
    token = "https://example.test/" + "path" * 20
    out = visible(render_to(nix_error, token))
    assert token in out
    assert not any(line.startswith(" " * len("× Error – ")) for line in out.splitlines())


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
