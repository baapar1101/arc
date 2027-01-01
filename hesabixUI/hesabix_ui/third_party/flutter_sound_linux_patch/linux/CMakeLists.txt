# Linux backend for flutter_sound 9.30.
# Upstream only ships a taudio stub, so this plugin implements the
# xyz.canardoux.flutter_sound_player / recorder method channels with PulseAudio.

cmake_minimum_required(VERSION 3.10)

set(PROJECT_NAME "flutter_sound")
project(${PROJECT_NAME} LANGUAGES CXX)

set(PLUGIN_NAME "flutter_sound_plugin")

list(APPEND PLUGIN_SOURCES
  "flutter_sound_plugin.cc"
)

add_library(${PLUGIN_NAME} SHARED
  ${PLUGIN_SOURCES}
)

apply_standard_settings(${PLUGIN_NAME})

set_target_properties(${PLUGIN_NAME} PROPERTIES
  CXX_VISIBILITY_PRESET hidden)
target_compile_definitions(${PLUGIN_NAME} PRIVATE FLUTTER_PLUGIN_IMPL)
target_compile_options(${PLUGIN_NAME} PRIVATE -Wno-unused-parameter)

target_include_directories(${PLUGIN_NAME} PRIVATE
  "${CMAKE_CURRENT_SOURCE_DIR}/include")
target_include_directories(${PLUGIN_NAME} INTERFACE
  "${CMAKE_CURRENT_SOURCE_DIR}/include")
target_link_libraries(${PLUGIN_NAME} PRIVATE flutter)
target_link_libraries(${PLUGIN_NAME} PRIVATE PkgConfig::GTK)
target_link_libraries(${PLUGIN_NAME} PRIVATE ${CMAKE_DL_LIBS})
find_package(Threads REQUIRED)
target_link_libraries(${PLUGIN_NAME} PRIVATE Threads::Threads)

set(flutter_sound_bundled_libraries
  ""
  PARENT_SCOPE
)
