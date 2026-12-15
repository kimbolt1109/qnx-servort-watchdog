cmake_minimum_required(VERSION 3.16)
project(servort LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
# QNX hides its extension APIs (SIGEV_PULSE_INIT, clock_gettime) from strict -std=c++17,
# so the QNX build uses -std=gnu++17; host builds stay strict.
if(CMAKE_SYSTEM_NAME STREQUAL "QNX")
  set(CMAKE_CXX_EXTENSIONS ON)
else()
  set(CMAKE_CXX_EXTENSIONS OFF)
endif()

if(MSVC)
    add_compile_options(/W4)
else()
    add_compile_options(-Wall -Wextra -Wpedantic)
endif()

# Pure ISO C++17 core: zero OS headers, zero heap allocations in the hot loop.
add_library(servort_core STATIC
    core/pid_controller.cpp
    core/safety_watchdog.cpp
    core/plant_model.cpp
)
target_include_directories(servort_core PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/core)

# Portable host simulator producing deterministic JSON/CSV telemetry traces.
add_executable(host_sim_cli platform/host/host_sim_cli.cpp)
target_link_libraries(host_sim_cli PRIVATE servort_core)

enable_testing()
add_executable(test_servort tests/test_servort.cpp)
target_link_libraries(test_servort PRIVATE servort_core)
add_test(NAME servort_core_tests COMMAND test_servort)

# QNX 8.0 target daemon. QNX keeps pthread/rt/dl inside libc: never pass
# -lpthread/-lrt/-ldl; the only extra library is slog2 for fault audit logging.
if(CMAKE_SYSTEM_NAME STREQUAL "QNX")
    add_executable(qnx_rt_daemon platform/qnx8/qnx_rt_daemon.cpp)
    target_link_libraries(qnx_rt_daemon PRIVATE servort_core slog2)
    # Command-line client for the daemon's name_attach("servort") RPC channel.
    add_executable(servort_ctl platform/qnx8/servort_ctl.cpp)
endif()
