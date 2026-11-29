# Copyright (c) 2023-2026 Wind River Systems, Inc.

# Some files that are built or installed are Apache-2.0 (for example
# include/joint_limits_copy/joint_limits.hpp).
LICENSE = "BSD-3-Clause AND Apache-2.0"

FILESEXTRAPATHS:prepend := "${THISDIR}/${BPN}:"
SRC_URI += "file://remove-ament-target-dependencies.patch \
            file://add-bullet-dependency.patch"
 
ROS_BUILDTOOL_DEPENDS += " \
    generate-parameter-library-py-native \
"
