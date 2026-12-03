cmake_minimum_required(VERSION 3.20...4.4)

project(game_solver_cpp LANGUAGES CXX)

set(PYBIND11_FINDPYTHON ON)
find_package(pybind11 CONFIG REQUIRED)

# -------------------------
# C++ implementation
# -------------------------

add_library(game_solver_cpp STATIC
    # ソースコードのパスはここに追加
    cpp/src/sample.cpp
)

target_compile_features(game_solver_cpp PUBLIC cxx_std_23)

target_include_directories(game_solver_cpp PUBLIC
    cpp/include
)

set_target_properties(game_solver_cpp PROPERTIES
    POSITION_INDEPENDENT_CODE ON
)

# Include the standalone sample in the compilation database without building it in the wheel.
add_executable(game_solver_cpp_sample EXCLUDE_FROM_ALL cpp/main.cpp)
target_link_libraries(game_solver_cpp_sample PRIVATE game_solver_cpp)

# -------------------------
# Python bindings
# -------------------------

pybind11_add_module(_core
    cpp/src/bindings.cpp
)

target_link_libraries(_core PRIVATE game_solver_cpp)

# -------------------------
# Python installation
# -------------------------

install(TARGETS _core
    LIBRARY DESTINATION game_solver
)
