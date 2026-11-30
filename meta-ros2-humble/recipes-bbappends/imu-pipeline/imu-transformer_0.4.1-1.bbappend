# Copyright (c) 2024 Wind River Systems, Inc.

ROS_BUILD_DEPENDS += " \
    eigen3-cmake-module \
"

# Some files that are built or installed are BSD-3-Clause (for example
# include/imu_transformer/tf2_sensor_msgs.h).
LICENSE = "GPL-3.0-only AND BSD-3-Clause"
