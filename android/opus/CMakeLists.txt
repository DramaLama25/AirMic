cmake_minimum_required(VERSION 3.22)
project(AirMicOpus LANGUAGES C)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(CMAKE_C_VISIBILITY_PRESET hidden)
set(OPUS_BUILD_SHARED_LIBRARY OFF CACHE BOOL "" FORCE)
set(OPUS_BUILD_TESTING OFF CACHE BOOL "" FORCE)
set(OPUS_BUILD_PROGRAMS OFF CACHE BOOL "" FORCE)
set(OPUS_HARDENING ON CACHE BOOL "" FORCE)
# Opus assertions use __FILE__ even in stripped builds. Keep local checkout
# and account names out of all packaged native ABIs.
file(TO_CMAKE_PATH "${OPUS_SRC}" OPUS_PORTABLE)
add_compile_options("-ffile-prefix-map=${OPUS_PORTABLE}=opus"
                    "-ffile-prefix-map=${CMAKE_CURRENT_SOURCE_DIR}=android/opus"
                    "-ffile-prefix-map=${CMAKE_CURRENT_BINARY_DIR}=build")
add_subdirectory("${OPUS_SRC}" opus-src EXCLUDE_FROM_ALL)
add_library(airmic_opus SHARED encoder.c)
target_link_libraries(airmic_opus PRIVATE opus m)
target_link_options(airmic_opus PRIVATE -Wl,--exclude-libs,ALL -Wl,-z,max-page-size=16384 -Wl,-z,relro,-z,now -Wl,--strip-all)
