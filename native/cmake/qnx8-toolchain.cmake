# QNX 8.0 SDP cross-compilation toolchain for the servort native companion.
#
# Usage (after sourcing qnxsdp-env.sh from the QNX SDP 8.0 installation):
#   cmake -S native -B native/build/qnx8-aarch64le \
#         -DCMAKE_TOOLCHAIN_FILE=native/cmake/qnx8-toolchain.cmake \
#         -DQNX_ARCH=aarch64le -DCMAKE_BUILD_TYPE=Release
#
# QNX_ARCH: aarch64le (Raspberry Pi 5) or x86_64 (QNX Everywhere QEMU).
# QNX keeps pthread/rt/dl inside libc: never pass -lpthread/-lrt/-ldl.
# The only extra target library is -lslog2 (linked by CMakeLists.txt on QNX).

set(CMAKE_SYSTEM_NAME QNX)
set(CMAKE_SYSTEM_VERSION 8.0)

if(NOT DEFINED QNX_ARCH)
    set(QNX_ARCH "aarch64le" CACHE STRING "QNX target arch: aarch64le or x86_64")
endif()

if(QNX_ARCH STREQUAL "aarch64le")
    set(CMAKE_SYSTEM_PROCESSOR aarch64)
    set(SERVORT_QCC_VARIANT "gcc_ntoaarch64le")
    set(SERVORT_NTO_TOOL_PREFIX "ntoaarch64")
elseif(QNX_ARCH STREQUAL "x86_64")
    set(CMAKE_SYSTEM_PROCESSOR x86_64)
    set(SERVORT_QCC_VARIANT "gcc_ntox86_64")
    set(SERVORT_NTO_TOOL_PREFIX "ntox86_64")
else()
    message(FATAL_ERROR "QNX_ARCH must be aarch64le or x86_64, got: ${QNX_ARCH}")
endif()

if(NOT DEFINED ENV{QNX_HOST} OR NOT DEFINED ENV{QNX_TARGET})
    message(FATAL_ERROR "QNX_HOST/QNX_TARGET not set; source qnxsdp-env.sh first")
endif()

# CMake needs the explicit .exe for a full compiler path on a Windows host.
if(CMAKE_HOST_WIN32)
    set(SERVORT_EXE_SUFFIX ".exe")
else()
    set(SERVORT_EXE_SUFFIX "")
endif()

set(CMAKE_C_COMPILER "$ENV{QNX_HOST}/usr/bin/qcc${SERVORT_EXE_SUFFIX}")
# q++ treats sources as C++ by default (plain qcc treats them as C).
set(CMAKE_CXX_COMPILER "$ENV{QNX_HOST}/usr/bin/q++${SERVORT_EXE_SUFFIX}")
set(CMAKE_AR "$ENV{QNX_HOST}/usr/bin/${SERVORT_NTO_TOOL_PREFIX}-ar${SERVORT_EXE_SUFFIX}" CACHE FILEPATH "")
set(CMAKE_RANLIB "$ENV{QNX_HOST}/usr/bin/${SERVORT_NTO_TOOL_PREFIX}-ranlib${SERVORT_EXE_SUFFIX}" CACHE FILEPATH "")
set(CMAKE_C_COMPILER_ARG1 "-V${SERVORT_QCC_VARIANT}")
set(CMAKE_CXX_COMPILER_ARG1 "-V${SERVORT_QCC_VARIANT}")

set(CMAKE_FIND_ROOT_PATH "$ENV{QNX_TARGET}/${QNX_ARCH}")
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE ONLY)
