"""nixlog – a small module for beautiful error output in Python.

Short form, if you like it that way::

    import nixlog as nix

    nix.err("cannot open file", "permission denied", hint="chmod +r")
    nix.warn("deprecated flag")

``err``, ``warn`` and ``config`` are the same objects as ``nix_error``,
``nix_warning`` and ``nix_config``.
"""

from ._core import nix_config, nix_error, nix_warning, reset
from ._core import nix_config as config
from ._core import nix_error as err
from ._core import nix_warning as warn

__all__ = [
    "config",
    "err",
    "nix_config",
    "nix_error",
    "nix_warning",
    "reset",
    "warn",
]
__version__ = "0.2.0"
