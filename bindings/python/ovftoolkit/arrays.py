"""NumPy array views used by OVFToolkit."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray


def ovfcoords(field, convention: str = "header") -> tuple[NDArray, NDArray]:
    """Return coordinates and values as (points, 3) and (points, components).

    The header convention uses OVF cell-center coordinates. Mumax centers the
    cuboid at zero, using its Index2Coord convention without simulation shifts.
    Values are a view of the field data.
    """
    data = field.data
    if data is None or data.ndim != 4:
        raise ValueError("ovfcoords requires rectangular field data")
    if not isinstance(convention, str):
        raise TypeError("convention must be a string")
    mode = convention.casefold()
    if mode not in ("header", "mumax"):
        raise ValueError("convention must be 'header' or 'Mumax'")
    grids = field.meshgrid()
    if mode == "mumax":
        grids = tuple(grid - (grid.min() + grid.max()) / 2 for grid in grids)
    return np.stack(grids, axis=-1).reshape(-1, 3), data.reshape(-1, data.shape[-1])


def complex_view(data: NDArray) -> NDArray:
    """View adjacent real/imaginary values as complex numbers without copying."""
    if not isinstance(data, np.ndarray):
        raise TypeError("complex_view requires a NumPy array")
    if data.ndim == 0 or data.shape[-1] % 2:
        raise ValueError("Complex data requires an even final dimension")

    if data.dtype == np.float32:
        complex_dtype = np.complex64
    elif data.dtype == np.float64:
        complex_dtype = np.complex128
    else:
        raise TypeError("complex_view requires float32 or float64 data")

    if data.strides[-1] != data.dtype.itemsize:
        raise ValueError("Complex data pairs must be contiguous in the final dimension")
    return data.view(complex_dtype)
