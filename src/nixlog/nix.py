"""Short facade for the common case.

    from nixlog import nix

    nix.err("cannot open file", "permission denied", hint="chmod +r")
    nix.warn("deprecated flag")
    nix.config(Style)

Same objects as :mod:`nixlog.nix_error` and friends, so configuration applies to
both spellings.
"""

from ._core import nix_config as config
from ._core import nix_error as err
from ._core import nix_warning as warn

__all__ = ["config", "err", "warn"]
