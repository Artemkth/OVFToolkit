import importlib.util
import sys

import numpy as np
import ovftoolkit as ovf

if not importlib.util.find_spec("plotly") or not importlib.util.find_spec("matplotlib"):
    sys.exit(77)

field = ovf.VField()
values = np.zeros((3, 5, 6, 3), dtype=np.float32)
values[:] = [1, 0.3, 0]
values[1, 2, 2] = 0
field.data = values
field.dummy_header(2e-9)
for axis in ("x", "y", "z"):
    figure = ovf.plot_magnetisation_slice(field, axis=axis, index=1)
    assert figure.data[0].type == "image"
    if axis != "x":
        assert len(figure.data) == 3
        assert any(value is not None for value in figure.data[2].x)
image = ovf.plot_magnetisation_slice(field, axis="z", index=1).data[0].z
assert image[2, 2, 3] == 0
assert image[2, 1, 3] == 255
arrows_dense = ovf.plot_magnetisation_slice(field, axis="z", index=1,
                                             style="arrows", stride=1)
arrows_sparse = ovf.plot_magnetisation_slice(field, axis="z", index=1,
                                              style="arrows", stride=3)
assert len(arrows_dense.data) == len(arrows_sparse.data) == 2
assert len(arrows_dense.data[1].x) > len(arrows_sparse.data[1].x) > 0
for bad in (0, -1, True):
    try:
        ovf.plot_magnetisation_slice(field, style="arrows", stride=bad)
    except ValueError:
        pass
    else:
        raise AssertionError("invalid arrow stride should fail")

try:
    ovf.plot_magnetisation_slice(field, backend="invalid")
except ValueError:
    pass
else:
    raise AssertionError("invalid backend should fail")
