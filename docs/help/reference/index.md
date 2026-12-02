# API reference

OVFToolkit exposes the same OVF data model through a C++ library and a typed
Python package.

- The [Python API](python.md) covers lazy readers, streaming writers, vector
  fields, metadata, NumPy views, mesh coordinates, and spectrum reduction.
- The [C++ API](../generated/cpp-api/index.html) is generated directly from the
  public headers with Doxygen.

The complete simulation and analysis pipelines remain in the
[worked examples](../examples/index.md).

## C++ stream I/O

`writeOVF(output, field)` writes a complete single-segment OVF file to an
`std::ostream`. A forward range of fields can be passed for a multi-segment
file. `VFieldFile::open(input)` and `read(input)` consume the remaining
`std::istream` bytes and eagerly load all segments. The stream reader buffers
its input, including for non-seekable streams; it does not retain a source for
lazy reloading after a segment is unloaded.

```cpp
#include <OVFParser.h>
#include <OVFWriter.h>
#include <sstream>

std::stringstream buffer(std::ios::in | std::ios::out | std::ios::binary);
auto written = VField::writeOVF(buffer, field);
if (!written) {
    // Handle written.error().
}
auto read = VField::VFieldFile::open(buffer);
if (!read) {
    // Handle read.error().
}
```

In 0.4.0, `OVFStreamWriter::create` takes a `VField::ScalarType` rather than
a byte count. Replace `sizeof(float)` with `VField::ScalarType::Float32`
and `sizeof(double)` with `VField::ScalarType::Float64`.
