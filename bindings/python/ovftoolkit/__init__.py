"""Python interface for reading and writing OOMMF vector-field files."""

from ._native import *
from .arrays import complex_view as complex_view
from .arrays import ovfcoords as ovfcoords
from .conversion import convert as convert
from .conversion import save_vtk as save_vtk
from .conversion import to_pyvista as to_pyvista
from .visualization import plot_magnetisation_slice as plot_magnetisation_slice
from .spectrum import eval_macroparams as eval_macroparams


def _restore_vfield(data: bytes):
    return VField.from_bytes(data)

