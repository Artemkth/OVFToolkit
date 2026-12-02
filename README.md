# OVFToolkit

OVFToolkit reads, writes, validates, converts, and processes OOMMF vector-field
(OVF) files. Most users will want one of two things:

1. the `ovftoolkit` Python package for NumPy-based analysis; or
2. the `ovf-convert` and `ovf-batchfft` command-line tools.

The C++23 parser underneath them reads OVF 1.0 and 2.0 files, rectangular and
irregular meshes, text and binary data, and multi-segment files. Segments are
loaded lazily, so memory use follows the data currently being processed rather
than the total file size.

## Python package

Optional conversion and visualization dependencies can be installed with:

```sh
pip install 'ovftoolkit[convert,plot,pyvista]'
```

`convert` provides PyVista and h5py for VTK and HDF5 export. The `pyvista`
extra provides PyVista for working with the returned dataset.
The `plot` extra installs Plotly and Matplotlib for interactive 2D plotting.
```python
import ovftoolkit as ovf

# field is an ovf.VField with loaded data
grid = ovf.to_pyvista(field)  # centered Mumax coordinates
# Use grid with PyVista's filters or plotting tools.
ovf.save_vtk(field, "field.vti", convention="header")
ovf.convert("input.ovf", "output.h5")
```

For an in-plane streamline plot coloured by magnetisation direction, use
`ovf.plot_magnetisation_slice(field, axis="z", index=0).show()`. The axis
can be `"x"`, `"y"`, or `"z"`; the index selects a cell layer and defaults
to the nonempty layer nearest the middle. An explicitly selected empty layer
raises `ValueError`. Zero and non-finite vectors are masked. Hue encodes the
in-plane direction, and the normal component blends towards white or black.
Plotly and Matplotlib provide the default streamlines with direction arrows;
`density` controls their density. Set `style="arrows", stride=6` for
sampled vectors, with larger stride producing fewer arrows. Use
`style="none"` for only the colour map, or `style="streams"` as a short
alias for `"streamlines"`. Set `color="black"` (or any Matplotlib colour)
for a fixed overlay colour;
the default adapts to the background.
Pass `theme="dark"` for a dark plot background; the default is `"light"`.
Plot axes automatically use a shared nm, µm, mm, or m scale based on the slice
extent and the header's mesh unit. Unrecognized mesh units are displayed as-is.

[![Magnetisation cross-section with coloured streamlines](docs/images/magnetisation-streamlines.png)](https://artemkth.github.io/OVFToolkit/interactive/magnetisation.html)

*A cross-section of `testing/test.ovf`, shown with the centred Mumax coordinate
convention. Click the image to explore the interactive Plotly version. Recreate
it in a notebook with:*

```python
with ovf.reader("testing/test.ovf") as source:
    field = source.read(0)

ovf.plot_magnetisation_slice(
    field, axis="z", style="streamlines", theme="dark"
).show()
```

Rectangular fields become VTK image cells, while irregular fields become
points. Three-component values are registered as vectors and include a derived
`magnitude` scalar. `convention="header"` preserves OVF coordinates. The
default `"mumax"` centers rectangular meshes and excludes Mumax simulation
shifts. Irregular fields require `convention="header"`. VTK output supports
`.vti`, `.vts`, `.vtu` and `.vtp` as appropriate for the mesh. HDF5 output
stores each segment under `/segments/NNNNNN`, with header metadata as JSON.
Existing output files are protected unless `overwrite=True` is supplied.

### Install

[OVFToolkit is available on PyPI](https://pypi.org/project/ovftoolkit/):

```sh
python -m pip install ovftoolkit
```

To install the latest source checkout instead:

```sh
git clone --recurse-submodules https://github.com/Artemkth/OVFToolkit.git
cd OVFToolkit
python -m pip install .
```

Published ABI3 wheels require only Python 3.12 or newer and NumPy. Python 3.10
and 3.11 remain supported through source installation, which additionally needs
a C++23 compiler and Python development headers. Install those
prerequisites with one of:

```sh
# Debian, Ubuntu, and derivatives
sudo apt update
sudo apt install build-essential python3-dev python3-venv

# Arch Linux and derivatives
sudo pacman -S --needed base-devel python

# Fedora
sudo dnf install gcc-c++ python3-devel
```

The Python build frontend supplies nanobind and a sufficiently recent CMake in
an isolated build environment.

### Use

Fields expose writable NumPy arrays. Files and their segments are lazy and can
be iterated without loading the complete dataset:

```python
import ovftoolkit as ovf

with ovf.reader("input.ovf") as source:
    for field in source:
        analyse(field.data)
```

Create a file by assigning a rectangular rank-4 or irregular rank-2 array.
`dummy_header` fills the required rectangular-grid metadata from the array
shape and cell size:

```python
field = ovf.VField()
field.data = array
field.dummy_header((dx, dy, dz))
field.header.update({
    "Title": "Example",
    ovf.OVFParameter.Desc: "Initial magnetisation",
})

with ovf.writer("output.ovf") as destination:
    destination.write(field)
```

Header mappings accept OVF2 token strings or `OVFParameter` enum members.
Updates are type-checked and atomic. Fields derived from the data shape, such
as `xnodes` and `valuedim`, are read-only on a field's attached header.

Fields can also be serialized as OVF bytes or pickled:

```python
import pickle

ovf_bytes = field.to_bytes()
restored = ovf.VField.from_bytes(ovf_bytes)
restored_from_pickle = pickle.loads(pickle.dumps(field))
```

Serialization deduces and validates a copy of the header and uses the OVF
representation, so the input field is unchanged.

For rectangular fields with coordinate metadata, `meshgrid()` returns
cell-center coordinate arrays aligned with the field data:

```python
x, y, z = field.meshgrid()
assert x.shape == y.shape == z.shape == field.data.shape[:-1]
```

Copy metadata between fields without overwriting the destination data shape:

```python
destination.header.copy_from(source.header)
```

Working programs live in [`examples/`](examples/). In particular,
[`create_ovf.py`](examples/create_ovf.py) creates a normalized in-plane vortex
and [`plot_ovf.py`](examples/plot_ovf.py) renders an OVF layer with NumPy and
Matplotlib. More examples will be linked here as they are added.

For local notebook work:

```sh
python -m pip install jupyterlab matplotlib
jupyter lab
```

## Command-line tools

| Tool | Purpose | Additional dependencies |
| --- | --- | --- |
| `ovf-convert` | Convert OVF to VTK XML or HDF5 | VTK and HDF5 |
| `ovf-batchfft` | Batch spectral analysis | FFTW and/or NVIDIA CUDA with cuFFT |

Detailed usage is documented in the
[`ovf-convert`](tools/ovf-convert/README.md) and
[`ovf-batchfft`](tools/batchfft/README.md) manuals.

When packaged builds are available, they are attached to the
[GitHub releases](https://github.com/Artemkth/OVFToolkit/releases). Unpack the
Windows archive and run the executables from its `bin` directory; the portable
archive carries the runtime DLLs it needs. CUDA archives additionally require a
compatible NVIDIA GPU and driver.

### Linux dependencies

For a complete CPU build containing both tools:

```sh
# Debian, Ubuntu, and derivatives
sudo apt update
sudo apt install build-essential cmake ninja-build \
  libcli11-dev libfftw3-dev libhdf5-dev libtbb-dev libvtk9-dev

# Arch Linux and derivatives
sudo pacman -S --needed base-devel cmake ninja cli11 fftw hdf5 \
  onetbb vtk netcdf

# Fedora
sudo dnf install gcc-c++ cmake ninja-build CLI11-devel fftw-devel hdf5-devel \
  tbb-devel vtk-devel netcdf-devel
```

OVFToolkit requires CMake 3.30 or newer. Some long-term-support distributions
ship an older CMake; in that case use a newer CMake package or a temporary
Python environment:

```sh
python3 -m venv .venv-build
. .venv-build/bin/activate
python -m pip install "cmake>=3.30"
```

### Build and install

With the dependencies installed, the complete build is deliberately short:

```sh
git submodule update --init --recursive
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DOVFTOOLKIT_BUILD_TOOLS=ON -DOVFTOOLKIT_USE_CUFFT=OFF
cmake --build build
cmake --install build --prefix "$HOME/.local"
```

The tools are installed under `$HOME/.local/bin`. Add that directory to
`PATH` if it is not already present. To run the test suite before installing:

```sh
ctest --test-dir build --output-on-failure
```

### Windows with vcpkg

Install Visual Studio 2022 with the C++ workload, CMake 3.30 or newer, Git, and
vcpkg. Set `VCPKG_ROOT` to your vcpkg directory. Forward slashes are used below
so paths such as `C:\Users\...` are never interpreted by CMake as escape
sequences.

> **VTK warning:** the default Windows build includes `ovf-convert`, so vcpkg
> builds VTK and its large dependency tree. A clean build can take a long time
> and many gigabytes. If you only need `ovf-batchfft`, use one of the no-VTK
> configurations below.

Build both CPU tools, including VTK/HDF5 conversion and FFTW analysis:

```powershell
$toolchain = "$env:VCPKG_ROOT/scripts/buildsystems/vcpkg.cmake".Replace('\', '/')
cmake -S . -B build -A x64 `
  "-DCMAKE_TOOLCHAIN_FILE=$toolchain" `
  -DOVFTOOLKIT_BUILD_TOOLS=ON `
  -DOVFTOOLKIT_USE_CUFFT=OFF
cmake --build build --config Release --parallel
cmake --install build --config Release --prefix build/stage
```

Build only the FFTW-based `ovf-batchfft`, without downloading or building VTK:

```powershell
$toolchain = "$env:VCPKG_ROOT/scripts/buildsystems/vcpkg.cmake".Replace('\', '/')
cmake -S . -B build-fftw -A x64 `
  "-DCMAKE_TOOLCHAIN_FILE=$toolchain" `
  -DVCPKG_MANIFEST_NO_DEFAULT_FEATURES=ON `
  -DVCPKG_MANIFEST_FEATURES=fftw `
  -DOVFTOOLKIT_BUILD_TOOLS=ON `
  -DOVFTOOLKIT_USE_FFTW=ON `
  -DOVFTOOLKIT_USE_CUFFT=OFF
cmake --build build-fftw --config Release --parallel
cmake --install build-fftw --config Release --prefix build-fftw/stage
```

Or build only the CUDA/cuFFT version without VTK or FFTW:

```powershell
$toolchain = "$env:VCPKG_ROOT/scripts/buildsystems/vcpkg.cmake".Replace('\', '/')
cmake -S . -B build-cuda -A x64 -T cuda=12.9 `
  "-DCMAKE_TOOLCHAIN_FILE=$toolchain" `
  -DVCPKG_MANIFEST_NO_DEFAULT_FEATURES=ON `
  -DOVFTOOLKIT_BUILD_TOOLS=ON `
  -DOVFTOOLKIT_USE_FFTW=OFF `
  -DOVFTOOLKIT_USE_CUFFT=ON
cmake --build build-cuda --config Release --parallel
cmake --install build-cuda --config Release --prefix build-cuda/stage
```

The staged executables and any required dynamic-library dependencies are placed
together in the stage `bin` directory. Change `cuda=12.9` to the installed CUDA
toolset version.

The vcpkg manifest has two default features:

- `convert` supplies the VTK/HDF5 stack for `ovf-convert`;
- `fftw` supplies the CPU backend for `ovf-batchfft`.

`VCPKG_MANIFEST_NO_DEFAULT_FEATURES=ON` is therefore the switch that avoids the
large conversion stack. Enabling `fftw` explicitly adds FFTW back without
adding VTK.

## Build selection

Optional project components use the same three-state convention:

| CMake setting | Meaning |
| --- | --- |
| `AUTO` | Build the component when its dependencies are usable. |
| `ON` | Require the component and stop configuration if required dependencies are missing. |
| `OFF` | Do not probe or build the component. |

The main settings are `OVFTOOLKIT_BUILD_TOOLS`,
`OVFTOOLKIT_BUILD_PYTHON_BINDING`, `OVFTOOLKIT_BUILD_WOLFRAM_BINDING`,
`OVFTOOLKIT_BUILD_MUMAX_RUNNER`, and `OVFTOOLKIT_BUILD_DOCS`. FFT backends are
selected independently with `OVFTOOLKIT_USE_FFTW` and
`OVFTOOLKIT_USE_CUFFT`.

The separately licensed mumax controller is packaged from
`tools/mumax-runner` as `ovftoolkit-mumax-runner`; it does not bundle CUDA,
mumax3, or `mumax-slave`.

## C++ library and developer documentation

The `ovfparser` C++23 library is always built. Its public interface uses
`std::span`, `std::mdspan`, `std::expected`, concepts, and RAII ownership. A
bundled Kokkos mdspan implementation is used when the standard library does not
yet provide a sufficiently recent `std::mdspan`.

When Doxygen is available, build the API documentation with:

```sh
cmake --build build --target ovftoolkit-docs
```

## License

Most original OVFToolkit source is distributed under the
[MIT License](LICENSE). The exception is `tools/mumax-runner/`, which is a
separate GPL-3.0-or-later distribution because its Go executable incorporates
mumax3. Third-party source and libraries retain their own licenses.

The license requirements of a binary depend on the components linked into it:

| Artifact | Distribution terms |
| --- | --- |
| `ovfparser` and the Python `ovftoolkit` wheel | MIT, with the notices for included dependencies. |
| `ovf-convert` | OVFToolkit code remains MIT; include the VTK, HDF5, NetCDF, and transitive dependency notices from the actual build. |
| CUDA-only `ovf-batchfft` | OVFToolkit code remains MIT; NVIDIA's terms also apply to any CUDA redistributables. |
| FFTW-linked `ovf-batchfft` | When FFTW is used under its GPL terms, distribute the executable under GPL-3.0-or-later and provide its complete corresponding source. Static and dynamic linking have the same licensing consequence. |
| FFTW-and-cuFFT `ovf-batchfft` | Not published by this project. OVFToolkit has no FFTW copyright-holder CUDA exception; obtain legal review or a commercial FFTW license before distributing such a binary. |
| `mumax-slave` and the mumax runner | GPL-3.0-or-later with mumax3's GPLv3 section 7 CUDA permission; provide the exact corresponding runner and mumax3 source. |
| `math-ovftoolkit` | OVFToolkit source remains MIT, but check the applicable Wolfram agreement before redistributing a WSTP-linked binary. |

See [LICENSING.md](LICENSING.md) for the release checklist and precise scope,
and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for the dependency
inventory. Packaged artifacts must carry the verbatim notices for the exact
direct and transitive libraries they contain; for vcpkg builds these are under
`vcpkg_installed/<triplet>/share/<port>/copyright`.
