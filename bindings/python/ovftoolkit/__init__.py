"""Python interface for reading and writing OOMMF vector-field files."""

from ._native import *
from .arrays import complex_view as complex_view
from .arrays import ovfcoords as ovfcoords
from .spectrum import eval_macroparams as eval_macroparams


def _restore_vfield(data: bytes):
    return VField.from_bytes(data)

