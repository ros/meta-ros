# Copyright (c) 2021 LG Electronics, Inc.

# Doesn't need runtime dependency on ceres-solver
ROS_EXEC_DEPENDS:remove = "ceres-solver"

inherit pkgconfig

# Some files that are built or installed are Apache-2.0 (for example
# include/fuse_core/fuse_macros.hpp).
LICENSE = "BSD-3-Clause AND Apache-2.0"
