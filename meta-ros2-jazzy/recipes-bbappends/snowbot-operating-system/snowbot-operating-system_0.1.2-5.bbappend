# Copyright (c) 2023 Wind River Systems, Inc.

# CMake Error at CMakeLists.txt:37 (qt5_wrap_cpp):
#   Unknown CMake command "qt5_wrap_cpp".
inherit ${@bb.utils.contains_any('ROS_WORLD_SKIP_GROUPS', ['qt5', 'pyqt5'], '', 'cmake_qt5', d)}

ROS_BUILDTOOL_DEPENDS += " \
    rosidl-default-generators-native \
"

# Some files that are built or installed are BSD-3-Clause (for example
# include/snowbot_operating_system/snow_display.h).
LICENSE = "BSD-2-Clause AND BSD-3-Clause"
