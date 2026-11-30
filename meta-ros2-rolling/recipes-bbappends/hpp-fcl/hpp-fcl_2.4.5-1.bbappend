# Copyright (c) 2022 Wind River Systems, Inc.

# The installed header
# include/hpp/fcl/collision_utility.h is LGPL-3.0-or-later.
LICENSE = "BSD-3-Clause AND LGPL-3.0-or-later"

ROS_BUILD_DEPENDS += "python3-numpy-native"

inherit python3native

# ERROR: hpp-fcl-2.1.3-1-r0 do_package: QA Issue: hpp-fcl: Files/directories were installed but not shipped in any package:
#   /usr/share/ament_index
#   /usr/share/ament_index/resource_index
#   /usr/share/ament_index/resource_index/packages
#   /usr/share/ament_index/resource_index/packages/hpp-fcl
# Please set FILES such that these items are packaged. Alternatively if they are unneeded, avoid installing them or delete them within do_install.
# hpp-fcl: 4 installed and not shipped files. [installed-vs-shipped]
#
# ros_ament_cmake.bbclass does this automatically, but this recipe inherits just ros_cmake.bbclass
FILES:${PN}:prepend = " \
    ${datadir}/ament_index \
"

# Boost 1.89 made Boost.System header-only and removed the compiled library
# and its CMake component, so find_package(Boost COMPONENTS system) fails
# with "Could NOT find Boost (missing: system)".
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI += "file://remove-boost-system.patch"
