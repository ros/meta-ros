# Copyright (c) 2022-2023 Wind River Systems, Inc.

ROS_BUILD_DEPENDS += " \
    service-msgs \
"

ROS_BUILDTOOL_DEPENDS = " \
    ament-cmake-ros-native \
    python3-numpy-native \
"

# Some files that are built or installed are Apache-2.0 (for example
# include/image_geometry/visibility_control.hpp).
LICENSE = "BSD-3-Clause AND Apache-2.0"
