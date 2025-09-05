# Disable ESP-IDF Git version integration so CMake no longer tries to run git describe
set(GIT_EXECUTABLE "" CACHE STRING "" FORCE)
cmake_minimum_required(VERSION 3.16.0)
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(xiao-mmwave)
