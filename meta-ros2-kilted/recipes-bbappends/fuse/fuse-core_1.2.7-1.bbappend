# Copyright (c) 2021 LG Electronics, Inc.

# Some files that are built or installed are Apache-2.0 (for example
# include/fuse_core/fuse_macros.hpp).
LICENSE = "BSD-3-Clause AND Apache-2.0"

# Doesn't need runtime dependency on ceres-solver
ROS_EXEC_DEPENDS:remove = "ceres-solver"

inherit pkgconfig
