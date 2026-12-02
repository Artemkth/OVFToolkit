#pragma once

#include "OVFHeader.h"
#include <algorithm>
#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <type_traits>

namespace VField {
    template<typename T>
    struct UintAnalogue {};
    template<typename T>
      requires(sizeof(T) == sizeof(std::uint16_t))
      struct UintAnalogue<T> {using type = std::uint16_t;};
    template<typename T>
      requires(sizeof(T) == sizeof(std::uint32_t))
      struct UintAnalogue<T> {using type = std::uint32_t;};
    template<typename T>
      requires(sizeof(T) == sizeof(std::uint64_t))
      struct UintAnalogue<T> {using type = std::uint64_t;};
    template<typename T>
      using UintAnalogue_t = typename UintAnalogue<T>::type;

    template<typename T>
      requires std::is_trivially_copyable_v<T>
      constexpr T byteSwap(T val)
      {
        if constexpr(sizeof(T) == 1)
          return val;
        else if constexpr(requires {typename UintAnalogue_t<T>; })
          return std::bit_cast<T>(std::byteswap(std::bit_cast<UintAnalogue_t<T>>(val)) );
        else
        {
          auto bytes = std::bit_cast<
            std::array<std::byte, sizeof(T)>>(val);
          std::ranges::reverse(bytes);

          return std::bit_cast<T>(bytes);
        }
      }

    inline constexpr auto requiresBSwap(OVFVersion ver)
    { return std::endian::native != (ver == OVFVersion::OVF1? std::endian::big : std::endian::little); }
}
