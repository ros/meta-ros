# Copyright (c) 2023 Wind River Systems, Inc.

ROS_BUILDTOOL_DEPENDS += " \
    eigen3-cmake-module \
    rosidl-default-generators-native \
"

# Some files that are built or installed are BSD-3-Clause (for example
# urdf/sick_lms1xx.urdf.xacro).
LICENSE = "LGPL-2.1-or-later AND BSD-3-Clause"
