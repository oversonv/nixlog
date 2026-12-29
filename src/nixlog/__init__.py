"""Small, dependency-free error output for Python programs.

Example::

    import nixlog

    nixlog.err("cannot open file", "permission denied", hint="check access")
    nixlog.warn("deprecated flag")
"""

from ._core import (
    excepthook,
    nix_config,
    nix_error,
    nix_warning,
    options,
    render_error,
    render_exception,
    render_warning,
    reset,
    style,
)

config = nix_config
err = nix_error
warn = nix_warning
render_err = render_error
render_warn = render_warning

__all__ = [
    "config",
    "err",
    "excepthook",
    "nix_config",
    "nix_error",
    "nix_warning",
    "options",
    "render_err",
    "render_error",
    "render_exception",
    "render_warn",
    "render_warning",
    "reset",
    "style",
    "warn",
]
__version__ = "0.3.0"
