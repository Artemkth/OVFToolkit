"""Conversion of OVF fields to PyVista and HDF5 datasets."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np


def _axis(header, name, size):
    step = header.get(name + "stepsize")
    low, high = header.get(name + "min"), header.get(name + "max")
    if step is None and low is not None and high is not None:
        step = (high - low) / size
    if step is None or not np.isfinite(step) or step <= 0:
        raise ValueError(f"{name} axis needs a finite positive step size")
    base = header.get(name + "base")
    if base is None:
        if low is not None:
            base = low + step / 2
        elif high is not None:
            base = high - step * (size - 0.5)
        else:
            raise ValueError(f"{name} axis needs a base or boundary")
    if not np.isfinite(base):
        raise ValueError(f"{name} axis base must be finite")
    return float(base), float(step)


def to_pyvista(field, *, convention="mumax"):
    """Create a PyVista dataset with OVF values at cell centers or points."""
    import pyvista as pv

    if not isinstance(convention, str) or convention.lower() not in ("mumax", "header"):
        raise ValueError("convention must be 'mumax' or 'header'")
    data = field.data
    if data is None:
        raise ValueError("field has no data")
    if data.ndim == 4:
        nz, ny, nx, components = data.shape
        axes = [_axis(field.header, name, size)
                for name, size in zip(("x", "y", "z"), (nx, ny, nz))]
        spacing = tuple(axis[1] for axis in axes)
        if convention.lower() == "mumax":
            origin = tuple(-n * step / 2 for n, step in zip((nx, ny, nz), spacing))
        else:
            origin = tuple(base - step / 2 for base, step in axes)
        grid = pv.ImageData(dimensions=(nx + 1, ny + 1, nz + 1),
                            spacing=spacing, origin=origin)
        values = np.array(data.reshape(-1, components), copy=True)
        attributes = grid.cell_data
    elif data.ndim == 2 and data.shape[1] > 3:
        if convention.lower() != "header":
            raise ValueError("irregular fields require convention='header'")
        grid = pv.PolyData(np.array(data[:, :3], copy=True))
        values = np.array(data[:, 3:], copy=True)
        components = values.shape[1]
        attributes = grid.point_data
    else:
        raise ValueError("field data must have rectangular or irregular shape")
    attributes["values"] = values[:, 0] if components == 1 else values
    if components == 3:
        attributes.set_vectors(values, "values")
        attributes["magnitude"] = np.linalg.norm(values, axis=1)
    grid.field_data["ovf_header_json"] = [json.dumps(_header_metadata(field.header))]
    return grid


def save_vtk(field, path, *, convention="mumax", overwrite=False):
    """Save a field as VTK XML; refuse to overwrite unless requested."""
    path = Path(path)
    if path.exists() and not overwrite:
        raise FileExistsError(path)
    grid = to_pyvista(field, convention=convention)
    suffix = path.suffix.lower()
    if suffix == ".vti" and grid.__class__.__name__ == "ImageData":
        pass
    elif suffix == ".vts" and grid.__class__.__name__ == "ImageData":
        grid = grid.cast_to_structured_grid()
    elif suffix == ".vtu":
        grid = grid.cast_to_unstructured_grid()
    elif suffix == ".vtp" and grid.__class__.__name__ == "PolyData":
        pass
    else:
        raise ValueError("extension must match the mesh: .vti/.vts for rectangular, .vtp for irregular, or .vtu")
    grid.save(path)


def _header_metadata(header):
    result = {}
    for key, value in header.items():
        name = key.name
        result[name] = value if isinstance(value, (str, int, float)) else value.name
    return result


def convert(source, destination, *, convention="header", overwrite=False):
    """Convert all segments of an OVF file to VTK XML or an HDF5 file."""
    from . import reader

    source, destination = Path(source), Path(destination)
    if source.resolve() == destination.resolve():
        raise ValueError("source and destination must differ")
    suffix = destination.suffix.lower()
    if suffix not in (".h5", ".hdf5", ".vti", ".vts", ".vtu", ".vtp"):
        raise ValueError("unsupported output extension")
    with reader(source) as fields:
        count = len(fields)
        if suffix in (".h5", ".hdf5"):
            import h5py

            with h5py.File(destination, "w" if overwrite else "x") as output:
                for index, field in enumerate(fields):
                    group = output.create_group(f"segments/{index:06d}")
                    data = field.data
                    if data is None:
                        raise ValueError(f"segment {index} has no data")
                    group.attrs["header_json"] = json.dumps(_header_metadata(field.header))
                    if data.ndim == 2:
                        group.create_dataset("points", data=data[:, :3])
                        data = data[:, 3:]
                    group.create_dataset("values", data=data)
            return
        paths = ([destination] if count == 1 else [
            destination.with_name(f"{destination.stem}.segment-{i:06d}{destination.suffix}")
            for i in range(count)])
        if not overwrite:
            for path in paths:
                if path.exists():
                    raise FileExistsError(path)
        for field, path in zip(fields, paths):
            save_vtk(field, path, convention=convention, overwrite=overwrite)
