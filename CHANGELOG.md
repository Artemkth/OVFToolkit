# Changelog

## 0.4.0

- Add one-shot C++ stream reading and writing, Python OVF bytes serialization,
  and `VField` pickling.
- Add atomic mapping-based header construction and updates, plus coordinate
  and NumPy helpers.
- Add optional VTK/HDF5 conversion and interactive Plotly magnetisation
  slices, including streamlines, arrows, automatic units, and themes.
  `to_pyvista()` returns a PyVista dataset for further processing.
- Refactor the OVF writer, remove Boost.Endian, and replace
  Boost.Program_options with CLI11.
- Update the CUDA 13 Mumax3 source fallback to the `dev` branch.

### C++ migration

`OVFStreamWriter::create` now accepts `VField::ScalarType::Float32` or
`VField::ScalarType::Float64` in place of the scalar size in bytes.
