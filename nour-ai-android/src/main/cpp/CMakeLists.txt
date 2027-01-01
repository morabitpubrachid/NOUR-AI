cmake_minimum_required(VERSION 3.22.1)
project(nour_engine LANGUAGES C CXX)

include(FetchContent)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(LLAMA_BUILD_SERVER OFF CACHE BOOL "" FORCE)
set(GGML_NATIVE OFF CACHE BOOL "" FORCE)
set(GGML_OPENMP OFF CACHE BOOL "" FORCE)
set(GGML_LLAMAFILE OFF CACHE BOOL "" FORCE)
set(LLAMA_OPENSSL OFF CACHE BOOL "" FORCE)

FetchContent_Declare(
    llama_cpp
    GIT_REPOSITORY https://github.com/ggml-org/llama.cpp.git
    GIT_TAG b13552
    GIT_SHALLOW TRUE
)
FetchContent_MakeAvailable(llama_cpp)

add_library(nour_engine SHARED nour_engine.cpp)
target_compile_features(nour_engine PRIVATE cxx_std_17)
target_include_directories(nour_engine PRIVATE ${llama_cpp_SOURCE_DIR}/include)
target_link_libraries(nour_engine PRIVATE llama)
if(ANDROID)
    find_library(android_log log REQUIRED)
    target_link_libraries(nour_engine PRIVATE ${android_log})
else()
    # Desktop build, used by CI to run the same native engine against the real model.
    set_target_properties(llama PROPERTIES POSITION_INDEPENDENT_CODE ON)
    find_package(JNI REQUIRED)
    target_include_directories(nour_engine PRIVATE ${JNI_INCLUDE_DIRS})
endif()
