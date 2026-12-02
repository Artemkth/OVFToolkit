"""Interactive visualization helpers for magnetisation fields."""

from __future__ import annotations

import numpy as np

from .conversion import _axis, to_pyvista


def _plotly_slice(field, axis, index, convention, density, style, stride):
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
    count = data.shape[2 - normal]
    if index is None:
        index = count // 2
    if isinstance(index, bool) or not isinstance(index, int) or not -count <= index < count:
        raise ValueError("slice index is outside the field")
    values = np.asarray(np.take(data, index, axis=2 - normal), dtype=np.float64)
    horizontal, vertical = {"x": (1, 2), "y": (0, 2), "z": (0, 1)}[axis]
    def coordinates(component, size):
        base, step = _axis(field.header, "xyz"[component], size)
        if convention.lower() == "mumax":
            base = -(size - 1) * step / 2
        return base + np.arange(size) * step, step

    x, dx = coordinates(horizontal, values.shape[1])
    y, dy = coordinates(vertical, values.shape[0])
    valid = np.isfinite(values).all(axis=-1) & np.any(values != 0, axis=-1)
    norm = np.linalg.norm(values, axis=-1)
    unit = np.divide(values, norm[..., None], out=np.zeros_like(values),
                     where=valid[..., None])
    hue = np.mod(np.arctan2(unit[..., vertical], unit[..., horizontal]) / (2 * np.pi), 1)
    rgb = hsv_to_rgb(np.stack((hue, np.ones_like(hue), np.ones_like(hue)), axis=-1))
    out = np.clip(unit[..., normal], 0, 1)[..., None]
    into = np.clip(-unit[..., normal], 0, 1)[..., None]
    rgba = np.concatenate((rgb * (1 - out - into) + out, valid[..., None]), axis=-1)
    rgba = np.round(rgba * 255).astype(np.uint8)
    fig = go.Figure(go.Image(z=rgba, x0=x[0], y0=y[0], dx=dx, dy=dy,
                             colormodel="rgba", hoverinfo="skip"))
    if style == "arrows":
        lines_x, lines_y = [], []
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
                head = arrow_length * 0.23 * magnitude
                left = tip - head * direction + head * 0.45 * perpendicular
                right = tip - head * direction - head * 0.45 * perpendicular
                lines_x.extend([tail[0], tip[0], None, left[0], tip[0], right[0], None])
                lines_y.extend([tail[1], tip[1], None, left[1], tip[1], right[1], None])
        fig.add_trace(go.Scattergl(x=lines_x, y=lines_y, mode="lines",
            line=dict(color="black", width=1), hoverinfo="skip", showlegend=False))
    elif valid.any() and min(values.shape[:2]) >= 2:
        # Work in scaled physical units to retain aspect ratio at nanometre scales.
        scale = max(dx, dy)
        xn, yn = x / scale, y / scale
        u = np.ma.masked_where(~valid, values[..., horizontal])
        v = np.ma.masked_where(~valid, values[..., vertical])
        canvas, axes = plt.subplots()
        try:
            stream = axes.streamplot(xn, yn, u, v, density=density)
            lines_x, lines_y, heads_x, heads_y = [], [], [], []
            for path in stream.lines.get_segments():
                lines_x.extend(path[:, 0] * scale)
                lines_y.extend(path[:, 1] * scale)
                lines_x.append(None)
                lines_y.append(None)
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
                size = min(dx, dy) * 1.5 / scale
                left = tip - size * direction + size * 0.45 * perpendicular
                right = tip - size * direction - size * 0.45 * perpendicular
                heads_x.extend([left[0] * scale, tip[0] * scale, right[0] * scale, None])
                heads_y.extend([left[1] * scale, tip[1] * scale, right[1] * scale, None])
            fig.add_trace(go.Scattergl(x=lines_x, y=lines_y, mode="lines",
                line=dict(color="black", width=1), hoverinfo="skip", showlegend=False))
            fig.add_trace(go.Scattergl(x=heads_x, y=heads_y, mode="lines",
                line=dict(color="black", width=1), hoverinfo="skip", showlegend=False))
        finally:
            plt.close(canvas)
    fig.update_layout(xaxis_title=f"{'xyz'[horizontal]} (m)",
                      yaxis_title=f"{'xyz'[vertical]} (m)",
                      template="plotly_white")
    fig.update_yaxes(scaleanchor="x", scaleratio=1, autorange=True)
    return fig


def _magnetisation_slice(field, axis, index, convention, seed_stride, compute_lines=True):
    import pyvista as pv
    from matplotlib.colors import hsv_to_rgb

    data = field.data
    if data is None or data.ndim != 4 or data.shape[-1] != 3:
        raise ValueError("magnetisation slice requires rectangular three-component data")
    if axis not in ("x", "y", "z"):
        raise ValueError("axis must be 'x', 'y', or 'z'")
    if isinstance(seed_stride, bool) or not isinstance(seed_stride, int) or seed_stride < 1:
        raise ValueError("seed_stride must be a positive integer")
    normal_axis = "xyz".index(axis)
    n = data.shape[2 - normal_axis]
    if index is None:
        index = n // 2
    if isinstance(index, bool) or not isinstance(index, int) or not -n <= index < n:
        raise ValueError("slice index is outside the field")
    index %= n
    grid = to_pyvista(field, convention=convention)
    origin = list(grid.center)
    origin[normal_axis] = grid.origin[normal_axis] + (index + 0.5) * grid.spacing[normal_axis]

    vectors = np.asarray(grid.cell_data["values"])
    valid = np.isfinite(vectors).all(axis=1) & np.any(vectors != 0, axis=1)
    if not valid.any():
        return pv.PolyData(), pv.PolyData()
    # Remove cells before interpolation so zero vectors remain holes in the mesh.
    section = grid.extract_cells(np.flatnonzero(valid)).slice(normal=axis, origin=origin)
    if section.n_cells == 0:
        return section, pv.PolyData()
    vectors = np.asarray(section.cell_data["values"], dtype=np.float64)
    magnitude = np.linalg.norm(vectors, axis=1)
    unit = vectors / magnitude[:, None]
    a, b = {"x": (1, 2), "y": (0, 2), "z": (0, 1)}[axis]
    hue = np.mod(np.arctan2(unit[:, b], unit[:, a]) / (2 * np.pi), 1.0)
    rgb = hsv_to_rgb(np.column_stack((hue, np.ones_like(hue), np.ones_like(hue))))
    out = np.clip(unit[:, normal_axis], 0, 1)[:, None]
    into = np.clip(-unit[:, normal_axis], 0, 1)[:, None]
    section.cell_data["direction_rgb"] = rgb * (1 - out - into) + out

    # VTK's stream tracer integrates point vectors on the section surface.
    projected = vectors.copy()
    projected[:, normal_axis] = 0
    section.cell_data["in_plane"] = projected
    if not compute_lines:
        return section, pv.PolyData()
    surface = section.cell_data_to_point_data(pass_cell_data=True)
    centers = section.cell_centers().points
    seeds = pv.PolyData(centers[::seed_stride])
    lines = surface.streamlines_from_source(
        seeds, vectors="in_plane", surface_streamlines=True,
        integration_direction="both", compute_vorticity=False)
    return section, lines


def plot_magnetisation_slice(field, *, axis="z", index=None,
                             convention="mumax", backend="plotly", density=1.2,
                             seed_stride=8, style="streamlines", stride=6,
                             plotter=None):
    """Create a Plotly figure or PyVista plotter of a cell-centred slice.

    Hue follows the in-plane direction; the positive normal component blends
    toward white, the negative component toward black. Zero and non-finite
    vectors are omitted. The result can be displayed with `show()`.
    """
    if style not in ("streamlines", "arrows"):
        raise ValueError("style must be 'streamlines' or 'arrows'")
    if isinstance(stride, bool) or not isinstance(stride, int) or stride < 1:
        raise ValueError("stride must be a positive integer")
    if backend == "plotly":
        if plotter is not None:
            raise ValueError("plotter is only supported by the pyvista backend")
        return _plotly_slice(field, axis, index, convention, density, style, stride)
    if backend != "pyvista":
        raise ValueError("backend must be 'plotly' or 'pyvista'")
    import pyvista as pv

    section, lines = _magnetisation_slice(
        field, axis, index, convention, seed_stride, compute_lines=style == "streamlines")
    if plotter is None:
        plotter = pv.Plotter()
    if section.n_cells:
        plotter.add_mesh(section, scalars="direction_rgb", rgb=True,
                         preference="cell", lighting=False, show_scalar_bar=False)
    if style == "arrows" and section.n_cells:
        points = section.cell_centers().points[::stride]
        vectors = np.array(section.cell_data["in_plane"][::stride], copy=True)
        valid = np.linalg.norm(vectors, axis=1) > 0
        if valid.any():
            seeds = pv.PolyData(points[valid])
            seeds.point_data.set_vectors(vectors[valid], "in_plane")
            bounds = section.bounds
            span = max(bounds[1] - bounds[0], bounds[3] - bounds[2], bounds[5] - bounds[4])
            arrows = seeds.glyph(orient="in_plane", scale=False, factor=span / 45)
            plotter.add_mesh(arrows, color="black", lighting=False)
    elif style == "streamlines" and lines.n_cells:
        plotter.add_mesh(lines, color="black", line_width=1, lighting=False)
    getattr(plotter, "view_" + {"x": "yz", "y": "xz", "z": "xy"}[axis])()
    return plotter
