cmake_minimum_required(VERSION 3.15)
project(hook_new LANGUAGES C CXX)

# ----------------------------------------------------------------------------
# Standards / output
# ----------------------------------------------------------------------------
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_C_STANDARD 99)

# Default to Release if no build type is given.
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release CACHE STRING "" FORCE)
endif()

# Force x64 target only.
if(NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
    message(FATAL_ERROR "hook_new must be built as x64.")
endif()

# Output everything into <repo>/builds/
set(BUILDS_DIR "${CMAKE_SOURCE_DIR}/builds")
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${BUILDS_DIR}")
set(CMAKE_LIBRARY_OUTPUT_DIRECTORY "${BUILDS_DIR}")
set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY "${BUILDS_DIR}")
foreach(cfg Debug Release RelWithDebInfo MinSizeRel)
    string(TOUPPER "${cfg}" CFG)
    set(CMAKE_RUNTIME_OUTPUT_DIRECTORY_${CFG} "${BUILDS_DIR}")
    set(CMAKE_LIBRARY_OUTPUT_DIRECTORY_${CFG} "${BUILDS_DIR}")
    set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY_${CFG} "${BUILDS_DIR}")
endforeach()

# ----------------------------------------------------------------------------
# Static MSVC runtime so the DLL has no CRT dependency.
# ----------------------------------------------------------------------------
if(MSVC)
    set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
endif()

# ----------------------------------------------------------------------------
# Bundled Lua 5.4 (re-used from the old hook tree)
# ----------------------------------------------------------------------------
set(LUA_DIR "${CMAKE_SOURCE_DIR}/../hook/engine/deps")
file(GLOB LUA_SOURCES "${LUA_DIR}/*.c")
list(FILTER LUA_SOURCES EXCLUDE REGEX ".*/(lua|luac)\\.c$")

# ----------------------------------------------------------------------------
# Our source files
# ----------------------------------------------------------------------------
file(GLOB CORE_SOURCES      "${CMAKE_SOURCE_DIR}/core/*.cpp")
file(GLOB OVERLAY_SOURCES   "${CMAKE_SOURCE_DIR}/overlay/*.cpp")
file(GLOB IPC_SOURCES       "${CMAKE_SOURCE_DIR}/ipc/*.cpp")
file(GLOB SCRIPTING_SOURCES "${CMAKE_SOURCE_DIR}/scripting/*.cpp")

add_library(hook_new SHARED
    ${CORE_SOURCES}
    ${OVERLAY_SOURCES}
    ${IPC_SOURCES}
    ${SCRIPTING_SOURCES}
    ${LUA_SOURCES}
)

set_target_properties(hook_new PROPERTIES
    OUTPUT_NAME "hook_new"
    PREFIX ""
    SUFFIX ".dll"
)

target_include_directories(hook_new PRIVATE
    "${CMAKE_SOURCE_DIR}"
    "${LUA_DIR}"
)

target_compile_definitions(hook_new PRIVATE
    WIN32_LEAN_AND_MEAN
    NOMINMAX
    _CRT_SECURE_NO_WARNINGS
    UNICODE
    _UNICODE
)

# Lua source files want to be compiled as C; they already are via file extension.
# Build Lua with the MSW path setup macro.
set_source_files_properties(${LUA_SOURCES} PROPERTIES
    COMPILE_DEFINITIONS "LUA_USE_WINDOWS"
)

if(MSVC)
    target_compile_options(hook_new PRIVATE /W3 /permissive- /Zc:__cplusplus)
endif()

# ----------------------------------------------------------------------------
# System libraries
# ----------------------------------------------------------------------------
target_link_libraries(hook_new PRIVATE
    user32
    d3d11
    d3d12
    d3dcompiler
    dxgi
    gdi32
    ole32
    oleaut32
    uuid
    dwmapi
    d2d1
    dwrite
)
