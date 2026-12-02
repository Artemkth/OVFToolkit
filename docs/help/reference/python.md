# Python API reference

Import the public package as:

```python
import ovftoolkit as ovf
```

## File access

### `reader(path, eager=False) -> Reader`

Open an OVF file. Data loading is lazy by default. `Reader` is a context
manager, sequence, and iterator over the file's segments.

```python
with ovf.reader("field.ovf") as source:
    first = source[0]
    metadata = source.header(0)
    for field in source:
        process(field)
```

`Reader` provides `read(segment=0)`, `header(segment=0)`, `close()`,
`closed`, `len(reader)`, indexed access, and iteration.

### `writer(path, segments=1, deduction_iterations=5) -> Writer`

Create a streaming OVF writer with automatic header deduction.

```python
with ovf.writer("result.ovf", segments=2) as destination:
    destination.write(first_field)
    destination.write(second_field)
```

`Writer` provides `write(field)`, `close()`, `closed`, `segments_written`, and
`deduction_report`.

## `VField`

`VField()` constructs an empty vector field. `VField(version)` selects an
`OVFVersion` explicitly.

| Member | Description |
| --- | --- |
| `header` | Mutable [`SegmentHeader`](#segmentheader) attached to the field. |
| `data` | Writable, zero-copy NumPy view. Assignment replaces the C++-owned storage and invalidates older views. |
| `complex_data` | Writable zero-copy complex view formed from adjacent real/imaginary values; the final dimension must be even. |
| `scalar_count` | Total number of stored scalar values. |
| `point_count` | Number of spatial points. |
| `point_dimension` | Number of values per point. |
| `meshgrid()` | Return `(x, y, z)` cell-centre grids shaped like `data[..., 0]`. |
| `to_bytes()` | Deduce and validate a copy of the header and serialize one binary OVF segment as `bytes`. |
| `VField.from_bytes(data)` | Load a single-segment OVF from `bytes`. |
| `dummy_header(cell_size, origin=None)` | Populate rectangular-grid metadata. `cell_size` may be an isotropic scalar or an `(x, y, z)` sequence. |
| `deduce(max_iterations=5)` | Deduce missing header fields in place and return the report. |
| `validate()` | Validate the header and data, raising `ValueError` on failure. |

`VField` also supports Python's `pickle.dumps(field)` and
`pickle.loads(data)`, using the same OVF serialization. The header must be
deducible and valid, and metadata is subject to the OVF representation. The
source field is not modified.

## `SegmentHeader`

`SegmentHeader` is a mutable mapping whose keys may be text names or
`OVFParameter` values. String keys use OVF2 tokens, matched case-insensitively
after normalization. It supports indexed access, assignment, deletion,
iteration, `get()`, `keys()`, `values()`, and `items()`.

Construct a standalone header with `SegmentHeader(mapping)`, or update an
existing one with `header.update(mapping)`:

```python
field.header.update({
    "Title": "Initial state",
    ovf.OVFParameter.Desc: "Relaxed magnetisation",
})
```

Values are checked according to the parameter type. `None` clears a value.
Updates are atomic: an invalid entry leaves the header unchanged.
Shape-derived fields on a header attached to a `VField` are read-only.

| Member | Description |
| --- | --- |
| `copy_from(source)` | Replace assignable metadata from another header while preserving protected data-shape fields on headers attached to a `VField`. |
| `validate()` | Validate the metadata or raise `ValueError`. |
| `version` | Parsed `OVFVersion`. |
| `point_count` | Declared point count, or `None`. |
| `point_dimension` | Declared value dimension, or `None`. |

The enums `OVFVersion`, `MeshType`, and `OVFParameter` provide typed values for
file versions, mesh types, and standard header fields.

## NumPy helpers

### `ovfcoords(field, convention="mumax") -> (coordinates, values)`

For a rectangular field, return coordinates shaped `(points, 3)` and a
zero-copy values view shaped `(points, components)`, in z-y-x point order.
`"mumax"` centers the mesh around zero, without simulation shifts.
`"header"` uses the coordinates in the OVF header. The field needs grid
dimensions and cell-coordinate metadata.

### `complex_view(data) -> numpy.ndarray`

View adjacent `float32` or `float64` values as complex numbers without copying.
The final axis must be contiguous and have even length.

### `eval_macroparams(file_name, mask=None, frequency_regex=...) -> numpy.recarray`

Reduce a multi-segment complex spectrum to spatially averaged components and
RMS amplitude. An optional non-negative mask supplies spatial weights. Three
components are named `mx`, `my`, and `mz`; other component counts use `m0` ...
`mN`. The returned record array also contains `f` and `rms` fields.

## Conversion and visualization

Install optional dependencies with `pip install 'ovftoolkit[convert,plot]'`.
The separate `pyvista` extra installs PyVista for working with its datasets.

### `to_pyvista(field, *, convention="mumax")`

Return a PyVista dataset. Rectangular data becomes `ImageData` cell data;
irregular data becomes `PolyData` point data and requires
`convention="header"`. Values are copied. Three-component data is registered
as `"values"` vectors with a derived `"magnitude"` scalar. The original
header is stored as JSON in `field_data["ovf_header_json"]`.

### `save_vtk(field, path, *, convention="mumax", overwrite=False)`

Save a single field as VTK XML. Rectangular fields support `.vti`, `.vts`,
or `.vtu`; irregular fields support `.vtp` or `.vtu`. Existing files are
protected unless `overwrite=True`.

### `convert(source, destination, *, convention="header", overwrite=False)`

Convert every segment from an OVF file to VTK XML or HDF5 (`.h5` or
`.hdf5`). Multiple VTK segments become numbered files; HDF5 contains groups
`/segments/NNNNNN`, with `values`, optional irregular `points`, and the
`header_json` attribute. HDF5 stores the original data and header coordinates;
the convention parameter controls VTK coordinate output.

### `plot_magnetisation_slice(field, *, axis="z", index=None, convention="mumax", density=1.2, style="streamlines", stride=6, color=None, theme="light")`

Return an interactive Plotly figure for a rectangular three-component field.
`axis` is `"x"`, `"y"`, or `"z"`. The default index is the nonempty
layer nearest the centre; an explicitly selected empty layer raises
`ValueError`. Zero and non-finite vectors are masked.

`style="streamlines"` (or `"streams"`) uses `density` to control the
streamline density. `style="arrows"` samples vectors every `stride` cells;
`style="none"` shows only the colour map. Hue represents the in-plane
direction, and the normal component blends towards white or black. Overlay
colours adapt to the local background unless a Matplotlib-compatible `color`
is supplied. `theme` is `"light"` or `"dark"`. Axis units are selected
from the mesh metadata and displayed extent.

```python
ovf.plot_magnetisation_slice(field, axis="z", style="arrows",
                             stride=8, theme="dark").show()
```
