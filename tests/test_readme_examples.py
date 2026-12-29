import re
from pathlib import Path

import nixlog


def python_examples():
    readme = Path(__file__).parents[1] / "README.md"
    text = readme.read_text(encoding="utf-8")
    return re.findall(r"```python\n(.*?)\n```", text, re.DOTALL)


def test_readme_usage_example_runs_and_matches_plain_output(capsys):
    nixlog.reset()
    example = python_examples()[0]
    exec(compile(example, "README.md", "exec"), {})
    assert capsys.readouterr().err == (
        "Error: cannot open config file\n"
        "More: /etc/app.toml: Permission denied\n"
        "hint – run with --config PATH or fix the file mode\n"
        "Warning: channel 'legacy' is deprecated\n"
        "hint – use 'spkg' instead\n"
    )


def test_readme_render_example_returns_plain_text():
    example = python_examples()[1]
    scope = {}
    exec(compile(example, "README.md", "exec"), scope)
    assert scope["text"] == "Error: cannot load settings\nMore: file not found\n"


def test_readme_configuration_example_runs():
    nixlog.reset()
    example = python_examples()[2]
    try:
        exec(compile(example, "README.md", "exec"), {})
        assert nixlog.options()["error_title"] == "Fatal"
        assert nixlog.options()["separator"] == " → "
    finally:
        nixlog.reset()


def test_readme_terminal_output_matches_renderers():
    import io
    import re

    class Terminal(io.StringIO):
        def isatty(self):
            return True

    nixlog.reset()
    readme = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    match = re.search(
        r"Terminal output looks like this:\n\n```\n(.*?)\n```", readme, re.DOTALL
    )
    stream = Terminal()
    output = nixlog.render_error(
        "cannot open config file",
        "/etc/app.toml: Permission denied",
        hint="run with --config PATH or fix the file mode",
        stream=stream,
        color=False,
        width=80,
    )
    output += nixlog.render_warning(
        "channel 'legacy' is deprecated",
        hint="use 'spkg' instead",
        stream=stream,
        color=False,
        width=80,
    )
    assert match is not None
    assert output.rstrip() == match.group(1)
