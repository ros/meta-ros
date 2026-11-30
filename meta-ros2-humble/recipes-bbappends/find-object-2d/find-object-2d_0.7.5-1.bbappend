# Copyright (c) 2023 Wind River Systems, Inc.

ROS_BUILDTOOL_DEPENDS += " \
    rosidl-default-generators-native \
"

# CMake Error at src/CMakeLists.txt:55 (QT5_ADD_RESOURCES):
#   Unknown CMake command "QT5_ADD_RESOURCES".
inherit ${@bb.utils.contains_any('ROS_WORLD_SKIP_GROUPS', ['qt5', 'qt5-widgets'], '', 'cmake_qt5', d)}

# package.xml declares "BSD" but the build also compiles PdfPlot
# (GPL-3.0-or-later), utilite (LGPL-3.0-or-later) and jsoncpp (MIT), so
# all are listed.
LICENSE = "BSD-3-Clause AND GPL-3.0-or-later AND LGPL-3.0-or-later AND MIT"
