import importlib.util
import json
import tempfile
from pathlib import Path

import numpy as np

import ovftoolkit as ovf

if not importlib.util.find_spec("pyvista") or not importlib.util.find_spec("h5py"):
    raise SystemExit(77)

import h5py
import pyvista as pv
from ovftoolkit.visualization import _magnetisation_slice

field = ovf.VField()
field.data = np.arange(24, dtype=np.float32).reshape(1, 2, 4, 3)
field.dummy_header((2.0, 3.0, 4.0))
field.header["Title"] = "Conversion test"

grid = ovf.to_pyvista(field)
assert grid.dimensions == (5, 3, 2)
np.testing.assert_allclose(grid.cell_centers().points[0], [-3, -1.5, 0])
np.testing.assert_array_equal(grid.cell_data["values"], field.data.reshape(-1, 3))
assert grid.active_vectors_name == "values"
assert grid.slice(normal="z").n_cells > 0
assert grid.glyph(orient="values", scale=False, factor=0.1).n_points > 0
assert json.loads(grid.field_data["ovf_header_json"][0])["Title"] == "Conversion test"

mag = ovf.VField()
mag.data = np.ones((3, 4, 5, 3), dtype=np.float32)
mag.data[1, 1, 1] = 0
mag.data[1, 1, 2] = [0, 0, 1]
mag.data[1, 1, 3] = [0, 0, -1]
mag.dummy_header(1.0)
for axis, count in (("x", 12), ("y", 15), ("z", 20)):
    section, lines = _magnetisation_slice(mag, axis, 1, "mumax", 2)
    assert section.n_cells == count - 1
    assert np.all(np.isfinite(section.cell_data["direction_rgb"]))
    assert lines.n_points > 0
section, _ = _magnetisation_slice(mag, "z", 1, "mumax", 2)
vectors = section.cell_data["values"]
rgb = section.cell_data["direction_rgb"]
np.testing.assert_allclose(rgb[np.all(vectors == [0, 0, 1], axis=1)], [[1, 1, 1]])
np.testing.assert_allclose(rgb[np.all(vectors == [0, 0, -1], axis=1)], [[0, 0, 0]])
empty = ovf.VField()
empty.data = np.zeros((1, 2, 2, 3), dtype=np.float32)
empty.dummy_header(1.0)
section, lines = _magnetisation_slice(empty, "z", None, "mumax", 1)
assert section.n_cells == lines.n_points == 0

irregular = ovf.VField()
irregular.data = np.array([[1, 2, 3, 4, 5, 6], [7, 8, 9, 10, 11, 12]], dtype=np.float64)
point_grid = ovf.to_pyvista(irregular, convention="header")
np.testing.assert_array_equal(point_grid.points, irregular.data[:, :3])
np.testing.assert_array_equal(point_grid.point_data["values"], irregular.data[:, 3:])

with tempfile.TemporaryDirectory() as directory:
    directory = Path(directory)
    for extension in (".vti", ".vts", ".vtu"):
        path = directory / ("field" + extension)
        ovf.save_vtk(field, path, convention="header")
        restored = pv.read(path)
        np.testing.assert_array_equal(restored.cell_data["values"], field.data.reshape(-1, 3))
        try:
            ovf.save_vtk(field, path)
        except FileExistsError:
            pass
        else:
            raise AssertionError("existing VTK output must be protected")
    ovf.save_vtk(irregular, directory / "points.vtp", convention="header")
    source = directory / "input.ovf"
    with ovf.writer(source, segments=2) as writer:
        writer.write(field)
        writer.write(field)
    ovf.convert(source, directory / "multi.vti")
    assert (directory / "multi.segment-000000.vti").exists()
    assert (directory / "multi.segment-000001.vti").exists()
    ovf.convert(source, directory / "multi.h5")
    with h5py.File(directory / "multi.h5") as hdf:
        np.testing.assert_array_equal(hdf["segments/000001/values"][:], field.data)
        assert json.loads(hdf["segments/000001"].attrs["header_json"])["Title"] == "Conversion test"
