"""nixlog – a small module for beautiful error output in Python."""

from ._core import nix_config, nix_error, nix_warning
from ._core import nix_config as config
from ._core import nix_error as err
from ._core import nix_warning as warn

__all__ = [
    "config",
    "err",
    "warn",
    "nix_config",
    "nix_error",
    "nix_warning",
]
__version__ = "0.1.0"
