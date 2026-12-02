"""Interactive visualization helpers for magnetisation fields."""

from __future__ import annotations

import numpy as np
import os

from .conversion import _axis


def _slice_index(data, axis, index):
    normal = "xyz".index(axis)
    dimension = 2 - normal
    count = data.shape[dimension]
    if index is None:
        valid = np.isfinite(data).all(axis=-1) & np.any(data != 0, axis=-1)
        occupied = np.any(valid, axis=tuple(i for i in range(3) if i != dimension))
        candidates = np.flatnonzero(occupied)
        if not len(candidates):
            raise ValueError("field contains no finite nonzero magnetisation vectors")
        center = count // 2
        index = int(min(candidates, key=lambda i: (abs(i - center), i)))
    if isinstance(index, bool) or not isinstance(index, int) or not -count <= index < count:
        raise ValueError("slice index is outside the field")
    index %= count
    layer = np.take(data, index, axis=dimension)
    if not np.any(np.isfinite(layer).all(axis=-1) & np.any(layer != 0, axis=-1)):
        raise ValueError(f"{axis} slice {index} contains no finite nonzero magnetisation vectors")
    return index


def _configure_notebook_renderer():
    if os.environ.get("PLOTLY_RENDERER"):
        return
    try:
        from IPython import get_ipython
        shell = get_ipython()
    except ImportError:
        return
    if shell is None or shell.__class__.__name__ != "ZMQInteractiveShell":
        return
    import plotly.io as pio
    if pio.renderers.default in ("", "browser"):
        pio.renderers.default = "notebook"


def _contrast_rgb(rgb):
    """Choose contrasting black/white or a rotated saturated hue."""
    from matplotlib.colors import hsv_to_rgb, rgb_to_hsv

    hsv = rgb_to_hsv(np.asarray(rgb, dtype=float))
    hue = np.mod(hsv[..., 0] + 1 / 3, 1)
    hue = np.floor(hue * 12 + 0.5) % 12 / 12
    result = hsv_to_rgb(np.stack((hue, np.ones_like(hue), np.ones_like(hue)), axis=-1))
    neutral = (hsv[..., 1] < 0.25) | (hsv[..., 2] < 0.25)
    monochrome = np.where(hsv[..., 2] < 0.5, 1.0, 0.0)
    return np.where(neutral[..., None], monochrome[..., None], result)


def _add_colored_lines(figure, groups):
    import plotly.graph_objects as go

    for color, (x, y) in groups.items():
        figure.add_trace(go.Scattergl(
            x=x, y=y, mode="lines", line=dict(color=color, width=2),
            hoverinfo="skip", showlegend=False))


def _append_line(groups, color, x, y):
    rgb = np.rint(np.clip(color, 0, 1) * 255).astype(int)
    key = f"rgb({rgb[0]},{rgb[1]},{rgb[2]})"
    xs, ys = groups.setdefault(key, ([], []))
    xs.extend(x)
    ys.extend(y)
    xs.append(None)
    ys.append(None)


def _display_units(header, span):
    """Choose one shared spatial unit from the displayed extent."""
    unit = header.get("meshunit")
    if isinstance(unit, str):
        parts = unit.split()
        if parts and all(part == parts[0] for part in parts):
            unit = parts[0]
    metres = {"m": 1.0, "mm": 1e-3, "um": 1e-6, "µm": 1e-6,
              "μm": 1e-6, "nm": 1e-9, "pm": 1e-12}
    if unit not in metres:
        return 1.0, unit or "mesh units"
    extent_m = span * metres[unit]
    if extent_m >= 1:
        target, label = 1.0, "m"
    elif extent_m >= 1e-3:
        target, label = 1e-3, "mm"
    elif extent_m >= 1e-6:
        target, label = 1e-6, "µm"
    else:
        target, label = 1e-9, "nm"
    return metres[unit] / target, label


def _plotly_slice(field, axis, index, convention, density, style, stride, color, theme):
    import matplotlib.pyplot as plt
    from matplotlib.colors import hsv_to_rgb
    import plotly.graph_objects as go

    data = field.data
    if data is None or data.ndim != 4 or data.shape[-1] != 3:
        raise ValueError("magnetisation slice requires rectangular three-component data")
    if axis not in ("x", "y", "z"):
        raise ValueError("axis must be 'x', 'y', or 'z'")
    if not isinstance(convention, str) or convention.lower() not in ("mumax", "header"):
        raise ValueError("convention must be 'mumax' or 'header'")
    if not np.isfinite(density) or density <= 0:
        raise ValueError("density must be positive and finite")
    normal = "xyz".index(axis)
    index = _slice_index(data, axis, index)
    values = np.asarray(np.take(data, index, axis=2 - normal), dtype=np.float64)
    horizontal, vertical = {"x": (1, 2), "y": (0, 2), "z": (0, 1)}[axis]
    def coordinates(component, size):
        base, step = _axis(field.header, "xyz"[component], size)
        if convention.lower() == "mumax":
            base = -(size - 1) * step / 2
        return base + np.arange(size) * step, step

    x, dx = coordinates(horizontal, values.shape[1])
    y, dy = coordinates(vertical, values.shape[0])
    factor, unit_label = _display_units(
        field.header, max(dx * len(x), dy * len(y)))
    x, y, dx, dy = x * factor, y * factor, dx * factor, dy * factor
    valid = np.isfinite(values).all(axis=-1) & np.any(values != 0, axis=-1)
    norm = np.linalg.norm(values, axis=-1)
    unit = np.divide(values, norm[..., None], out=np.zeros_like(values),
                     where=valid[..., None])
    hue = np.mod(np.arctan2(unit[..., vertical], unit[..., horizontal]) / (2 * np.pi), 1)
    rgb = hsv_to_rgb(np.stack((hue, np.ones_like(hue), np.ones_like(hue)), axis=-1))
    out = np.clip(unit[..., normal], 0, 1)[..., None]
    into = np.clip(-unit[..., normal], 0, 1)[..., None]
    rgba = np.concatenate((rgb * (1 - out - into) + out, valid[..., None]), axis=-1)
    contrast = _contrast_rgb(rgba[..., :3])
    if color is not None:
        contrast[...] = color
    rgba = np.round(rgba * 255).astype(np.uint8)
    fig = go.Figure(go.Image(z=rgba, x0=x[0], y0=y[0], dx=dx, dy=dy,
                             colormodel="rgba", hoverinfo="skip"))
    if style == "arrows":
        groups = {}
        arrow_length = 0.65 * stride * min(dx, dy)
        for row in range(0, values.shape[0], stride):
            for col in range(0, values.shape[1], stride):
                if not valid[row, col]:
                    continue
                vector = unit[row, col, [horizontal, vertical]]
                magnitude = np.linalg.norm(vector)
                if magnitude == 0:
                    continue
                vector = vector * arrow_length
                tip = np.array([x[col], y[row]]) + vector / 2
                tail = tip - vector
                direction = vector / np.linalg.norm(vector)
                perpendicular = np.array([-direction[1], direction[0]])
                head = arrow_length * 0.38 * magnitude
                left = tip - head * direction + head * 0.6 * perpendicular
                right = tip - head * direction - head * 0.6 * perpendicular
                color = contrast[row, col]
                _append_line(groups, color, [tail[0], tip[0]], [tail[1], tip[1]])
                _append_line(groups, color, [left[0], tip[0], right[0]],
                             [left[1], tip[1], right[1]])
        _add_colored_lines(fig, groups)
    elif style == "streamlines" and valid.any() and min(values.shape[:2]) >= 2:
        # Work in scaled physical units to retain aspect ratio at nanometre scales.
        scale = max(dx, dy)
        xn, yn = x / scale, y / scale
        u = np.ma.masked_where(~valid, values[..., horizontal])
        v = np.ma.masked_where(~valid, values[..., vertical])
        canvas, axes = plt.subplots()
        try:
            stream = axes.streamplot(xn, yn, u, v, density=density)
            groups = {}
            for path in stream.lines.get_segments():
                for start_point, end_point in zip(path[:-1], path[1:]):
                    midpoint = (start_point + end_point) * scale / 2
                    col = np.clip(round((midpoint[0] - x[0]) / dx), 0, len(x) - 1)
                    row = np.clip(round((midpoint[1] - y[0]) / dy), 0, len(y) - 1)
                    _append_line(groups, contrast[row, col],
                        [start_point[0] * scale, end_point[0] * scale],
                        [start_point[1] * scale, end_point[1] * scale])
                if len(path) < 2:
                    continue
                middle = len(path) // 2
                start, end = path[max(0, middle - 1)], path[middle]
                direction = end - start
                length = np.linalg.norm(direction)
                if length == 0:
                    continue
                direction /= length
                perpendicular = np.array([-direction[1], direction[0]])
                tip = end
                size = min(dx, dy) * 2.5 / scale
                left = tip - size * direction + size * 0.6 * perpendicular
                right = tip - size * direction - size * 0.6 * perpendicular
                col = np.clip(round((tip[0] * scale - x[0]) / dx), 0, len(x) - 1)
                row = np.clip(round((tip[1] * scale - y[0]) / dy), 0, len(y) - 1)
                _append_line(groups, contrast[row, col],
                    [left[0] * scale, tip[0] * scale, right[0] * scale],
                    [left[1] * scale, tip[1] * scale, right[1] * scale])
            _add_colored_lines(fig, groups)
        finally:
            plt.close(canvas)
    fig.update_layout(xaxis_title=f"{'xyz'[horizontal]} ({unit_label})",
                      yaxis_title=f"{'xyz'[vertical]} ({unit_label})",
                      template="plotly_dark" if theme == "dark" else "plotly_white")
    fig.update_yaxes(scaleanchor="x", scaleratio=1, autorange=True)
    return fig

def plot_magnetisation_slice(field, *, axis="z", index=None,
                             convention="mumax", density=1.2,
                             style="streamlines", stride=6,
                             color=None, theme="light"):
    """Create a Plotly figure of a cell-centred slice.

    Hue follows the in-plane direction; the positive normal component blends
    toward white, the negative component toward black. Zero and non-finite
    vectors are omitted. Pass a Matplotlib color name or RGB value in `color`
    to use one colour for all arrows and streamlines; None uses local contrast.
    `style` selects "streamlines" (also "streams"), "arrows", or "none".
    `theme` selects a light or dark background and axis labels.
    The result can be displayed with `show()`.
    """
    if style == "streams":
        style = "streamlines"
    if style not in ("streamlines", "arrows", "none"):
        raise ValueError("style must be 'streamlines', 'streams', 'arrows', or 'none'")
    if theme not in ("light", "dark"):
        raise ValueError("theme must be 'light' or 'dark'")
    if isinstance(stride, bool) or not isinstance(stride, int) or stride < 1:
        raise ValueError("stride must be a positive integer")
    if color is not None:
        from matplotlib.colors import to_rgb
        color = to_rgb(color)
    fig = _plotly_slice(field, axis, index, convention, density, style, stride, color, theme)
    _configure_notebook_renderer()
    return fig
