#include<variant>
#include<algorithm>
#include<vector>
#include<array>
#include<type_traits>
#include<string>
#include<utility>
#include<iomanip>
#include<cstdint>
#include<format>
#include<mutex>
#include<limits>
#include<format>
#include"OVFWriter.h"
#include"OVFDictionary.h"
//endian conversion
#include<boost/endian/conversion.hpp>

#if defined(_WIN32)
#include <windows.h>
#include <winioctl.h>
#endif

using std::operator""sv;

namespace VField
{
    //decimal places for header parameter output
    const auto _header_precision { 8u };
    
    inline constexpr std::string_view getName(OVFVersion version, OVFParameter parameter)
    { return paramToken(parameter, version).value(); }

    //next a specification for OVF 'recepies' is required!
    //first the type to define optional header-dependant boolean
    using HeadPred_t = bool (*)(const OVFHeader&);
    using OptPred_t = std::variant<bool, HeadPred_t>;

    //first specification for 
    template<std::size_t N>
      struct RecipeEntry {
        std::array<OVFParameter, N> params;
        OptPred_t skipped {false};
        OptPred_t required{true};
      };
    //comment specialization
    template<>
      struct RecipeEntry<0>
      {
        std::array<std::string_view, 1> params;
        const OptPred_t skipped {false};
        const OptPred_t required{true};

        constexpr RecipeEntry(std::string_view text): params({text}) {}
      };

    template<std::size_t N>
      requires( N > 0 )
      RecipeEntry(
          OVFParameter (&&)[N],
          OptPred_t = false,
          OptPred_t = false
          ) -> RecipeEntry<N>;

    RecipeEntry(std::string_view) -> RecipeEntry<0>;

    template<std::size_t N>
      using re = RecipeEntry<N>;

    template<std::size_t... N>
      constexpr auto makeRecipe(RecipeEntry<N>... args)
      { return std::tuple<RecipeEntry<N>...> {args...}; }
    //recepies for different version headers, executed sequentially
    template<OVFVersion v>
      requires (v != OVFVersion::Unknown)
      constexpr auto HeaderRecipe {std::tuple<>{}};

    //common helpers
    //writers should not be called on undefined mesh by design, hence the assert
    inline bool hasRectMesh(const OVFHeader& head)
    { assert( head.contains(OVFParameter::Mtype) ); return head.meshType() == MeshType::Rectangular; }
    inline bool hasIrregMesh(const OVFHeader& head)
    { assert( head.contains(OVFParameter::Mtype) ); return head.meshType() == MeshType::Irregular; }

    constexpr auto SupportedVersions = std::array{OVFVersion::OVF1, OVFVersion::OVF2} ;

    template<>
    constexpr auto HeaderRecipe<OVFVersion::OVF1> = makeRecipe(
        re{{OVFParameter::Title}},
        re{.params={OVFParameter::Desc}, .required=false},
        re{"Data specifications:"},
        re{{OVFParameter::Vunit, OVFParameter::Munit, OVFParameter::Vmult}},
        re{"Grid specifications:"},
        re{{OVFParameter::Mtype}},
        re{
            .params={
                OVFParameter::Xnodes, OVFParameter::Ynodes, OVFParameter::Znodes,
                OVFParameter::Xstep,  OVFParameter::Ystep,  OVFParameter::Zstep,
                OVFParameter::Xbase,  OVFParameter::Ybase,  OVFParameter::Zbase
            },
            .skipped=hasIrregMesh
        },
        re{
            .params={OVFParameter::Pcount},
            .skipped=hasRectMesh
        },
        re{"Miscellaneous data:"},
        re{{ OVFParameter::Xmin, OVFParameter::Ymin, OVFParameter::Zmin,
                              OVFParameter::Xmax, OVFParameter::Ymax, OVFParameter::Zmax  }},
        re{.params={ OVFParameter::Bound, OVFParameter::Vmin, OVFParameter::Vmax }, .required=false}
    );
    template<>
    constexpr auto HeaderRecipe<OVFVersion::OVF2> = makeRecipe(
        re{{OVFParameter::Title}},
        re{.params={OVFParameter::Desc}, .required=false},
        re{"Data specifications:"},
        re{{OVFParameter::Vlabels, OVFParameter::Vdim, OVFParameter::Vunit, OVFParameter::Munit}},
        re{"Grid specifications:"},
        re{{OVFParameter::Mtype}},
        re{.params={
                OVFParameter::Xnodes, OVFParameter::Ynodes, OVFParameter::Znodes,
                OVFParameter::Xstep,  OVFParameter::Ystep,  OVFParameter::Zstep,
                OVFParameter::Xbase,  OVFParameter::Ybase,  OVFParameter::Zbase
            }, .skipped=hasIrregMesh
        },
        re{.params={OVFParameter::Pcount}, .skipped=hasRectMesh},
        re{"Miscellaneous data:"},
        re{{ OVFParameter::Xmin, OVFParameter::Ymin, OVFParameter::Zmin,
                        OVFParameter::Xmax, OVFParameter::Ymax, OVFParameter::Zmax  }}
    );
    
    static_assert(
        []<std::size_t... I>(std::index_sequence<I...>) {
          return ( not std::is_same_v<std::remove_cvref_t<decltype(HeaderRecipe<SupportedVersions[I]>)>, std::tuple<>> and ...);
        }(std::make_index_sequence<SupportedVersions.size()>{}),
        "Every supported OVF version must have a header recipe!" );

    //turn recipes into serialized representation with following pairs:
    struct StepDescriptor {
      std::variant<OVFParameter, std::string_view> target;
      std::size_t entry_id; //number in HeaderRecipe array to fetch required or skipped
    };

    template<std::size_t... N>
      constexpr auto flattenRecipe(RecipeEntry<N>... entries)
      {
        std::array<StepDescriptor, (entries.params.size() + ... + 0)> result;
        auto out = result.begin();

        auto append = [&](std::size_t id, const auto& entry)
        {
          out = std::ranges::transform(entry.params, out, 
              [id](auto param){return StepDescriptor{param, id}; }).out;
        };

        [&]<std::size_t... I>(std::index_sequence<I...>) {
          (append(I, entries), ...);
        }(std::index_sequence_for<RecipeEntry<N>...>{});

        return result;
      }

    template<OVFVersion v>
      constexpr auto HeaderRecipeFlat = std::apply( []<std::size_t... N>(RecipeEntry<N>... entries){return flattenRecipe(entries...);} ,HeaderRecipe<v>);

    inline auto strip(std::string_view s) -> std::string_view
    {
      constexpr auto ws {" \t\r\n"sv};
      const auto first = s.find_first_not_of(ws);
      if( first == s.npos ) //if it is white spaces all through, just return empty
        return {};

      return s.substr(first, s.find_last_not_of(ws) - first + 1);
    }
    auto splitLines(std::string_view text)
    { return text | std::views::split("\n"sv) | std::views::transform([](auto r) {return strip({r.begin(), r.end()});}); }
    //then some of the functions to write warious parts of header
    template<OVFVersion ver, const auto& list, std::size_t I>
    inline bool writeField(std::ostream& out, const OVFHeader& header)
    {
        constexpr StepDescriptor desc { list[I] };
        constexpr auto target  { desc.target };

        if constexpr( std::holds_alternative<std::string_view>(target) )
        {
          for ( const auto line: splitLines(std::get<std::string_view>(target)) )
          { out << std::format("## {}\n", line); }
        }
        else
        {
          constexpr auto p {  std::get<OVFParameter> (target) };
          constexpr auto token { getName(ver, p) };

          if constexpr ( p == OVFParameter::Mtype )
          { out << std::format("# {}: {}\n", token, header.meshType() == MeshType::Rectangular? "rectangular" : "irregular"); }
          else {
            const auto expectedVal { header.lookup<p>() };
            assert( expectedVal ); //should not be called on non-existing values by design
            const auto& val { expectedVal.value().get() };

            if constexpr( p == OVFParameter::Desc )
            {
              for (const auto line: splitLines(val) )
              { out << std::format("# {}: {}\n", token, line); }
            }
            else
              out << std::format("# {}: {}\n", token, val );
          }
        }

        return out.good();
    }

    inline bool getBoolPredRes(const OVFHeader& head, OptPred_t pred)
    {
      return std::visit([&head](const auto& token)->bool{
            using TokenType = std::remove_cvref_t<decltype(token)>;
            if constexpr(std::is_same_v<TokenType, bool>)
              return token;
            else
              return token(head);
          }, pred);
    }

    template<OVFVersion ver>
      WriteResult writeHeader(std::ostream& out, const OVFHeader& header)
      {
        constexpr auto& recipeListing { HeaderRecipeFlat<ver> };

        static_assert(
            std::ranges::none_of(ParamUniverse,
              [&](const auto p) {
                return std::ranges::count( recipeListing, decltype(StepDescriptor::target){p}, &StepDescriptor::target ) > 1;
              }), "Each parameter must appear at most once per recipe!" );

        //check that version is consistent
        assert(ver == header.version());

        const auto [skippedList, requiredList] = std::apply(
            [&](const auto&... entries) {
              return std::pair{
                std::array<bool, sizeof...(entries)>{ getBoolPredRes(header, entries.skipped)... },
                std::array<bool, sizeof...(entries)>{ getBoolPredRes(header, entries.required)...}
              };
            }, HeaderRecipe<ver> );

        //check that all the needed outputs are there in the header, produce error otherwise
        auto missingParameters {
          std::views::filter( recipeListing, [&](const StepDescriptor& desc){
                auto& [target, id] = desc;
                return not std::holds_alternative<std::string_view>(target) and
                       not skippedList[id] and requiredList[id] and
                       not header.contains(std::get<OVFParameter>(target));
              }) | std::views::transform( [](const StepDescriptor& desc) { return paramName( std::get<OVFParameter>(desc.target) ); } )
        };
        if (not missingParameters.empty())
          return std::unexpected( 
              WriteError{ WriteErrorCode::InvalidHeader,
              std::format("Folowing parameters are required but are missing from the header: {:n:s}; aborting write!", missingParameters) }
            ); 

        out << std::setprecision( _header_precision );
        //and finally output
        const auto fileWriteSuccess{
          [&]<std::size_t... I>(std::index_sequence<I...>){
            //iterate over recipe steps
            return ((skippedList[recipeListing[I].entry_id] //skip what is flagged for skip
                                                      //as well as missing optional (not required) header items
                     or (not requiredList[recipeListing[I].entry_id] and not header.contains( std::get<OVFParameter>(recipeListing[I].target) ))
                     //protected by this point by previous check for missing parameters
                     or writeField<ver, recipeListing, I>(out, header)) and ... );
          }(std::make_index_sequence<recipeListing.size()>{})
        };

        if (not fileWriteSuccess)
          return std::unexpected( 
            WriteError{ WriteErrorCode::StreamFailure, "File system error during writing of the header! Abandoning!" } );
        return {};
      }

    //and a template binary data writer
    template<typename T>
    struct UintAnalogue {};
    template<> struct UintAnalogue<float> {using type = std::uint32_t;};
    template<> struct UintAnalogue<double> {using type = std::uint64_t;};


    template<typename T>
      inline void WriteBinaryData(std::ostream& out, const OVFVersion& version, const VField& field)
      {
        //TODO: port to std::endian
        auto tVal {TestVal<T>};
        std::vector<T> buff;
        const T* outData = field.data<T>();
        if( (boost::endian::order::native == boost::endian::order::little && version == OVFVersion::OVF1) ||
            boost::endian::order::native == boost::endian::order::big )
        {
          buff = field.dataCopy<T>();
          outData = buff.data();
          boost::endian::endian_reverse_inplace( *reinterpret_cast<typename UintAnalogue<T>::type*>(&tVal) );
        }
        out.write(reinterpret_cast<const std::ostream::char_type*>(&tVal), 
            sizeof(T)/sizeof(std::ostream::char_type));
        for(T& value: buff)
          boost::endian::endian_reverse_inplace(
              *reinterpret_cast<typename UintAnalogue<T>::type*>(&value));
        const char* outBuff = reinterpret_cast<const std::ostream::char_type*>(outData);
        out.write(outBuff, static_cast<std::streamsize>(field.dataSizeBytes()));
      }

    auto getHeaderWriter(const VField& field) -> std::expected<std::pair<OVFVersion, decltype(&writeHeader<SupportedVersions[0]>)>, WriteError>
    {
      //start with defining the static LUT for the header writer
      static constexpr auto HeaderWriters {
          []<std::size_t... I>(std::index_sequence<I...>){
            return std::array{  &writeHeader<SupportedVersions[I]>... };
          }(std::make_index_sequence<SupportedVersions.size()>{})
      };

      if( not field.header().contains<OVFParameter::VersionString>() )
        return std::unexpected(WriteError{ WriteErrorCode::InvalidHeader,
            "The header doesn't have version defined! VersionString was not set!" });

      const auto version { field.header().version() };
      const auto it { std::ranges::find(SupportedVersions, version) };
      if ( it == SupportedVersions.cend())
        return std::unexpected(WriteError{WriteErrorCode::UnsupportedVersion,
            "Unimplemented OVF version output, aborting!" });

      return { {version, HeaderWriters[it - SupportedVersions.cbegin()]} };
    }

    WriteResult writeSegment(std::ostream& out, const VField& field)
    {
      if( !field.isWeaklyAddressable())
        return std::unexpected(WriteError{
            WriteErrorCode::InvalidField,
            "The vector field is not weakly addressable"});

      const auto lookupRes { getHeaderWriter(field) };
      if (not lookupRes)
        return std::unexpected(lookupRes.error());
      
      const auto [version, writer]  = lookupRes.value();

      out << "# Begin: Segment\n# Begin: Header\n";
      auto headerResult = writer(out, field.header());
      if (not headerResult)
        return std::unexpected( headerResult.error() );

      out << "# End: Header\n# Begin: Data binary "<<field.scalarSizeBytes() << "\n";
      switch(field.scalarType())
      {
        //TODO: bake in supported type lookup table
        case VField::ScalarType::Float32:
          WriteBinaryData<float>(out, version, field);
          break;
        case VField::ScalarType::Float64:
          WriteBinaryData<double>(out, version, field);
          break;
        default:
          return std::unexpected( WriteError{
              WriteErrorCode::InvalidField,
              std::format("The array data type is unimplemented, or the array is empty!") });
      }

      out << "# End: Data binary " <<field.scalarSizeBytes() << "\n" << "# End: Segment";
      out.flush();
      if(!out.good())
        return std::unexpected(WriteError{
            WriteErrorCode::StreamFailure,
            "File status bad after finishing the work!"
          });
      return {};
    }

    WriteResult writeOVF(const std::filesystem::path& path, const VField& field)
    {
        std::ofstream output(path, std::ios_base::out | std::ios_base::binary |
                                   std::ios_base::trunc);
        if(!output.good())
            return std::unexpected(WriteError{
                WriteErrorCode::StreamFailure, "Unable to open output file", path});

        const auto versionStringContainer { field.header().lookup<OVFParameter::VersionString>() };
        if( not versionStringContainer )
          return std::unexpected( WriteError{
              WriteErrorCode::InvalidHeader, "No version string was provided in header/no version set! Aborting!", path} );
        output << std::format("{}\n# Segment count: 1\n", versionStringContainer.value().get() );
        auto result = writeSegment(output, field);
        if(!result)
        {
            result.error().path = path;
            result.error().segment = 0;
            return result;
        }
        if(!output.good())
            return std::unexpected(WriteError{
                WriteErrorCode::StreamFailure, "Failed while writing output file", path});
        return {};
    }

    struct OVFSegmentSink::State
    {
        struct Region {
            std::uint64_t offset{};
            std::size_t pointCount{};
            std::size_t pointDimension{};
            std::size_t pointsWritten{};
        };

        std::filesystem::path path{};
        std::fstream output{};
        std::vector<Region> regions{};
        std::size_t scalarSizeBytes{};
        OVFVersion version{OVFVersion::Unknown};
        std::mutex mutex{};
        bool closed{};
    };

    namespace {
        bool prepareSparseOutput(const std::filesystem::path& path)
        {
#if defined(_WIN32)
            const auto handle = CreateFileW(path.c_str(), GENERIC_WRITE,
                FILE_SHARE_READ, nullptr, CREATE_ALWAYS,
                FILE_ATTRIBUTE_NORMAL, nullptr);
            if(handle == INVALID_HANDLE_VALUE)
                return false;
            DWORD returned{};
            // Sparse support is a performance hint. Filesystems without it
            // still receive the same seek-and-overwrite construction.
            (void)DeviceIoControl(handle, FSCTL_SET_SPARSE, nullptr, 0,
                                  nullptr, 0, &returned, nullptr);
            CloseHandle(handle);
            return true;
#else
            (void)path;
            return false;
#endif
        }

        WriteError streamError(OVFSegmentSink::State& state,
                               std::string message,
                               std::optional<std::size_t> segment = {})
        {
            return {WriteErrorCode::StreamFailure, std::move(message),
                    state.path, segment};
        }

        template<class Scalar>
        WriteResult writeStreamPoints(OVFSegmentSink::State& state,
                                      std::size_t segment,
                                      std::span<const Scalar> values,
                                      std::size_t points,
                                      std::size_t dimension)
        {
            std::scoped_lock lock(state.mutex);
            if(state.closed || segment >= state.regions.size())
                return std::unexpected(streamError(
                    state, "The streaming OVF writer is closed", segment));
            if(sizeof(Scalar) != state.scalarSizeBytes)
                return std::unexpected(WriteError{
                    WriteErrorCode::InvalidField,
                    std::format("Segment expects {}-byte scalars, not {}-byte scalars",
                                state.scalarSizeBytes, sizeof(Scalar)),
                    state.path, segment});

            auto& region = state.regions[segment];
            if(dimension != region.pointDimension ||
               values.size() != points * dimension)
                return std::unexpected(WriteError{
                    WriteErrorCode::InvalidField,
                    std::format("Segment point dimension is {}, but streamed view has dimension {}",
                                region.pointDimension, dimension),
                    state.path, segment});
            if(points > region.pointCount - region.pointsWritten)
                return std::unexpected(WriteError{
                    WriteErrorCode::InvalidField,
                    "Streamed point view exceeds the segment's declared point count",
                    state.path, segment});
            if(points == 0)
                return {};

            const auto scalarOffset = region.pointsWritten * region.pointDimension;
            const auto byteOffset = region.offset + scalarOffset * sizeof(Scalar);
            state.output.seekp(static_cast<std::streamoff>(byteOffset), std::ios_base::beg);
            if(!state.output.good())
                return std::unexpected(streamError(
                    state, "Failed to seek to the segment payload", segment));

            if((boost::endian::order::native == boost::endian::order::little &&
                state.version == OVFVersion::OVF1) ||
               boost::endian::order::native == boost::endian::order::big)
            {
                std::vector<Scalar> converted(values.begin(), values.end());
                for(auto& value : converted)
                    boost::endian::endian_reverse_inplace(
                        *reinterpret_cast<typename UintAnalogue<Scalar>::type*>(&value));
                state.output.write(reinterpret_cast<const char*>(converted.data()),
                    static_cast<std::streamsize>(converted.size() * sizeof(Scalar)));
            }
            else
                state.output.write(reinterpret_cast<const char*>(values.data()),
                    static_cast<std::streamsize>(values.size_bytes()));

            if(!state.output.good())
                return std::unexpected(streamError(
                    state, "Failed while writing segment points", segment));
            region.pointsWritten += points;
            return {};
        }
    }

    OVFSegmentSink::OVFSegmentSink(State* state, std::size_t segment) noexcept:
        state_(state), segment_(segment) {}

    WriteResult OVFSegmentSink::writeContiguous(std::span<const float> values,
                                                std::size_t points,
                                                std::size_t dimension)
    { return writeStreamPoints(*state_, segment_, values, points, dimension); }

    WriteResult OVFSegmentSink::writeContiguous(std::span<const double> values,
                                                std::size_t points,
                                                std::size_t dimension)
    { return writeStreamPoints(*state_, segment_, values, points, dimension); }

    std::size_t OVFSegmentSink::pointsWritten() const noexcept
    {
        return state_ && segment_ < state_->regions.size()
            ? state_->regions[segment_].pointsWritten : 0;
    }
    std::size_t OVFSegmentSink::pointsRemaining() const noexcept
    {
        if(!state_ || segment_ >= state_->regions.size()) return 0;
        const auto& region = state_->regions[segment_];
        return region.pointCount - region.pointsWritten;
    }
    bool OVFSegmentSink::complete() const noexcept
    { return state_ && pointsRemaining() == 0; }
    bool OVFSegmentSink::good() const noexcept
    { return state_ && !error_ && !state_->closed && state_->output.good(); }

    OVFStreamWriter::OVFStreamWriter(std::unique_ptr<OVFSegmentSink::State> state,
                                     std::size_t segments):
        state_(std::move(state))
    {
        sinks_.reserve(segments);
        for(std::size_t segment = 0; segment < segments; ++segment)
            sinks_.push_back(OVFSegmentSink{state_.get(), segment});
    }

    OVFStreamWriter::~OVFStreamWriter() { abort(); }
    OVFStreamWriter::OVFStreamWriter(OVFStreamWriter&&) noexcept = default;
    OVFStreamWriter& OVFStreamWriter::operator=(OVFStreamWriter&&) noexcept = default;

    std::expected<OVFStreamWriter, WriteError> OVFStreamWriter::create(
        const std::filesystem::path& path, std::span<const OVFHeader> headers,
        std::size_t scalarSizeBytes)
    {
        if(headers.empty())
            return std::unexpected(WriteError{
                WriteErrorCode::EmptyInput, "No segment headers were provided", path});
        if(scalarSizeBytes != sizeof(float) && scalarSizeBytes != sizeof(double))
            return std::unexpected(WriteError{
                WriteErrorCode::InvalidField,
                "Binary OVF streaming supports only 4-byte and 8-byte scalars", path});

        if(!headers.front().contains(OVFParameter::VersionString))
            return std::unexpected(WriteError{
                WriteErrorCode::InvalidHeader,
                "The first segment has no OVF version signature", path, 0});
        const auto version = headers.front().version();
        if(version != OVFVersion::OVF1 && version != OVFVersion::OVF2)
            return std::unexpected(WriteError{
                WriteErrorCode::UnsupportedVersion,
                "Streaming output supports OVF versions 1 and 2", path, 0});
        auto state = std::make_unique<OVFSegmentSink::State>();
        state->path = path;
        state->scalarSizeBytes = scalarSizeBytes;
        state->version = version;
        state->regions.reserve(headers.size());
        const bool precreated = prepareSparseOutput(path);
        auto openMode = std::ios_base::in | std::ios_base::out |
                        std::ios_base::binary;
        if(!precreated) openMode |= std::ios_base::trunc;
        state->output.open(path, openMode);
        if(!state->output.good())
            return std::unexpected(WriteError{
                WriteErrorCode::StreamFailure, "Unable to open output file", path});

        state->output << std::setprecision(8);
        state->output << headers.front().requireAs<std::string>(OVFParameter::VersionString)
                      << "\n# Segment count: " << headers.size() << '\n';
        for(std::size_t segment = 0; segment < headers.size(); ++segment)
        {
            const auto& header = headers[segment];
            const auto versionLookupResult { getHeaderWriter(segment) };
            if(header.version() != version)
                return std::unexpected(WriteError{
                    WriteErrorCode::IncompatibleVersions,
                    "All segments must declare the same OVF version", path, segment});
            const auto pointCount = header.pointCount();
            const auto pointDimension = header.pointDimension();
            if(!pointCount || !pointDimension)
                return std::unexpected(WriteError{
                    WriteErrorCode::InvalidHeader,
                    "Segment header has no determinate point shape", path, segment});
            if(segment != 0) state->output << '\n';
            state->output << "# Begin: Segment\n# Begin: Header\n";
            if(auto result = writeHeader(state->output, version, header); !result)
                return result.error();
            state->output << "# End: Header\n# Begin: Data binary "
                          << scalarSizeBytes << '\n';

            if(scalarSizeBytes == sizeof(float))
            {
                auto test = TestVal<float>;
                if((boost::endian::order::native == boost::endian::order::little &&
                    version == OVFVersion::OVF1) ||
                   boost::endian::order::native == boost::endian::order::big)
                    boost::endian::endian_reverse_inplace(
                        *reinterpret_cast<std::uint32_t*>(&test));
                state->output.write(reinterpret_cast<const char*>(&test), sizeof(test));
            }
            else
            {
                auto test = TestVal<double>;
                if((boost::endian::order::native == boost::endian::order::little &&
                    version == OVFVersion::OVF1) ||
                   boost::endian::order::native == boost::endian::order::big)
                    boost::endian::endian_reverse_inplace(
                        *reinterpret_cast<std::uint64_t*>(&test));
                state->output.write(reinterpret_cast<const char*>(&test), sizeof(test));
            }

            const auto offset = state->output.tellp();
            if(offset < 0 || *pointCount > std::numeric_limits<std::size_t>::max() / *pointDimension)
                return std::unexpected(WriteError{
                    WriteErrorCode::InvalidHeader,
                    "Segment payload size is not representable", path, segment});
            const auto scalarCount = *pointCount * *pointDimension;
            if(scalarCount > static_cast<std::size_t>(
                    std::numeric_limits<std::streamoff>::max()) / scalarSizeBytes)
                return std::unexpected(WriteError{
                    WriteErrorCode::InvalidHeader,
                    "Segment payload is too large for stream offsets", path, segment});
            state->regions.push_back({static_cast<std::uint64_t>(offset),
                                      *pointCount, *pointDimension, 0});
            state->output.seekp(static_cast<std::streamoff>(scalarCount * scalarSizeBytes),
                                std::ios_base::cur);
            state->output << "# End: Data binary " << scalarSizeBytes
                          << "\n# End: Segment";
            if(!state->output.good())
                return std::unexpected(WriteError{
                    WriteErrorCode::StreamFailure,
                    "Failed while preparing segment payload regions", path, segment});
        }
        state->output.flush();
        if(!state->output.good())
            return std::unexpected(WriteError{
                WriteErrorCode::StreamFailure, "Failed while preparing output file", path});
        return OVFStreamWriter{std::move(state), headers.size()};
    }

    std::size_t OVFStreamWriter::segmentCount() const noexcept
    { return sinks_.size(); }
    OVFSegmentSink& OVFStreamWriter::segment(std::size_t index)
    { return sinks_.at(index); }
    const OVFSegmentSink& OVFStreamWriter::segment(std::size_t index) const
    { return sinks_.at(index); }

    WriteResult OVFStreamWriter::finalize()
    {
        if(!state_ || state_->closed)
            return std::unexpected(WriteError{
                WriteErrorCode::StreamFailure, "The streaming OVF writer is closed",
                state_ ? state_->path : std::filesystem::path{}});
        for(std::size_t segment = 0; segment < sinks_.size(); ++segment)
        {
            if(sinks_[segment].error())
                return std::unexpected(*sinks_[segment].error());
            if(!sinks_[segment].complete())
                return std::unexpected(WriteError{
                    WriteErrorCode::InvalidField,
                    std::format("Segment is incomplete: {} points remain",
                                sinks_[segment].pointsRemaining()),
                    state_->path, segment});
        }
        state_->output.flush();
        if(!state_->output.good())
            return std::unexpected(streamError(*state_, "Failed to flush output file"));
        state_->closed = true;
        state_->output.close();
        return {};
    }

    void OVFStreamWriter::abort() noexcept
    {
        if(state_ && !state_->closed)
        {
            state_->closed = true;
            state_->output.close();
        }
    }
}
