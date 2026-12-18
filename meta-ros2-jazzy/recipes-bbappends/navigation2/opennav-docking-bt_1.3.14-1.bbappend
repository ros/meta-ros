# Copyright (c) 2025 Wind River Systems, Inc.

# opennav-docking-bt/1.3.5/recipe-sysroot/opt/ros/jazzy/include/rclcpp/rclcpp/exceptions/exceptions.hpp:71:79:
# error: declaration of 'invalid_index' shadows a member of 'rclcpp::exceptions::InvalidNodeNameError' [-Werror=shadow]
CXXFLAGS += "-Wno-error=shadow"

# opennav-docking-bt/1.3.14-1/recipe-sysroot/usr/include/c++/15.3.0/bits/shared_ptr_base.h:2039:7: error: potential null pointer dereference [-Werror=null-dereference]
CXXFLAGS += "-Wno-error=null-dereference"
