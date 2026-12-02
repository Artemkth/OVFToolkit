import importlib.util
import sys
from unittest.mock import patch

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
from ovftoolkit.visualization import _display_units
for header, span, expected_factor, expected_unit in (
    ({"meshunit": "m"}, 2e-7, 1e9, "nm"),
    ({"meshunit": "m"}, 2e-6, 1e6, "µm"),
    ({"meshunit": "nm"}, 2000, 0.001, "µm"),
):
    factor, unit = _display_units(header, span)
    np.testing.assert_allclose(factor, expected_factor)
    assert unit == expected_unit
assert _display_units({"meshunit": "custom"}, 10) == (1.0, "custom")
for axis in ("x", "y", "z"):
    figure = ovf.plot_magnetisation_slice(field, axis=axis, index=1)
    assert figure.data[0].type == "image"
    if axis != "x":
        assert len(figure.data) > 1
        assert any(value is not None for trace in figure.data[1:] for value in trace.x)
image = ovf.plot_magnetisation_slice(field, axis="z", index=1).data[0].z
assert image[2, 2, 3] == 0
assert image[2, 1, 3] == 255
nm_figure = ovf.plot_magnetisation_slice(field, axis="z", index=1, style="arrows")
assert nm_figure.layout.xaxis.title.text == "x (nm)"
np.testing.assert_allclose(nm_figure.data[0].dx, 2.0)
micron = ovf.VField()
micron.data = np.ones((1, 2, 4, 3), dtype=np.float32)
micron.dummy_header(1e-6)
micron_figure = ovf.plot_magnetisation_slice(micron, style="arrows")
assert micron_figure.layout.xaxis.title.text == "x (µm)"
np.testing.assert_allclose(micron_figure.data[0].dx, 1.0)
background_only = ovf.plot_magnetisation_slice(field, index=1, style="none")
assert len(background_only.data) == 1
streams = ovf.plot_magnetisation_slice(field, index=1, style="streams")
streamlines = ovf.plot_magnetisation_slice(field, index=1, style="streamlines")
assert len(streams.data) == len(streamlines.data) > 1
for left, right in zip(streams.data[1:], streamlines.data[1:]):
    assert left.line.color == right.line.color
    assert list(left.x) == list(right.x)
    assert list(left.y) == list(right.y)
light = ovf.plot_magnetisation_slice(field, style="arrows", theme="light")
dark = ovf.plot_magnetisation_slice(field, style="arrows", theme="dark")
assert light.layout.template.layout.paper_bgcolor == "white"
assert dark.layout.template.layout.paper_bgcolor == "rgb(17,17,17)"
try:
    ovf.plot_magnetisation_slice(field, theme="invalid")
except ValueError:
    pass
else:
    raise AssertionError("invalid themes should fail")

layered = ovf.VField()
layers = np.zeros((5, 3, 4, 3), dtype=np.float32)
layers[1, :, :, 0] = 1
layers[3, :, :, 1] = 1
layered.data = layers
layered.dummy_header(1.0)
default = ovf.plot_magnetisation_slice(layered, style="arrows")
selected = ovf.plot_magnetisation_slice(layered, index=1, style="arrows")
np.testing.assert_array_equal(default.data[0].z, selected.data[0].z)
try:
    ovf.plot_magnetisation_slice(layered, index=2)
except ValueError as error:
    assert "slice 2" in str(error)
else:
    raise AssertionError("an empty selected layer should be reported")

if importlib.util.find_spec("IPython"):
    import plotly.io as pio
    from ovftoolkit.visualization import _configure_notebook_renderer
    original_renderer = pio.renderers.default
    class ZMQInteractiveShell:
        pass
    try:
        with patch("IPython.get_ipython", return_value=ZMQInteractiveShell()):
            with patch.dict("os.environ", {}, clear=False):
                import os
                os.environ.pop("PLOTLY_RENDERER", None)
                pio.renderers.default = "browser"
                _configure_notebook_renderer()
                assert pio.renderers.default == "notebook"
                pio.renderers.default = "jupyterlab"
                _configure_notebook_renderer()
                assert pio.renderers.default == "jupyterlab"
                os.environ["PLOTLY_RENDERER"] = "browser"
                pio.renderers.default = "browser"
                _configure_notebook_renderer()
                assert pio.renderers.default == "browser"
    finally:
        pio.renderers.default = original_renderer
arrows_dense = ovf.plot_magnetisation_slice(field, axis="z", index=1,
                                             style="arrows", stride=1)
arrows_sparse = ovf.plot_magnetisation_slice(field, axis="z", index=1,
                                              style="arrows", stride=3)
assert len(arrows_dense.data) > 1 and len(arrows_sparse.data) > 1
assert sum(len(trace.x) for trace in arrows_dense.data[1:]) > sum(
    len(trace.x) for trace in arrows_sparse.data[1:]) > 0
from ovftoolkit.visualization import _contrast_rgb
np.testing.assert_allclose(_contrast_rgb(np.array([
    [1, 1, 1], [0, 0, 0], [1, 0, 0],
])), [[0, 0, 0], [1, 1, 1], [0, 1, 0]], atol=1e-12)
contrasting = ovf.VField()
contrasting.data = np.array([[[[0.01, 0, -1], [1, 0, 0], [0.01, 0, 1]]]],
                            dtype=np.float32)
contrasting.dummy_header(1)
figure = ovf.plot_magnetisation_slice(contrasting, style="arrows", stride=1)
colors = {trace.line.color for trace in figure.data[1:]}
assert {"rgb(255,255,255)", "rgb(0,255,0)", "rgb(0,0,0)"} <= colors
for style in ("arrows", "streamlines"):
    for color, expected in (("black", "rgb(0,0,0)"), ("#ff00ff", "rgb(255,0,255)")):
        figure = ovf.plot_magnetisation_slice(field, axis="z", index=1,
                                              style=style, stride=1, color=color)
        assert len(figure.data) > 1
        assert {trace.line.color for trace in figure.data[1:]} == {expected}
try:
    ovf.plot_magnetisation_slice(field, color="not-a-color")
except ValueError:
    pass
else:
    raise AssertionError("invalid colours should fail")
for bad in (0, -1, True):
    try:
        ovf.plot_magnetisation_slice(field, style="arrows", stride=bad)
    except ValueError:
        pass
    else:
        raise AssertionError("invalid arrow stride should fail")

try:
    ovf.plot_magnetisation_slice(field, backend="pyvista")
except TypeError:
    pass
else:
    raise AssertionError("the removed PyVista plotting backend should fail")
