# Copyright (c) 2026 Wind River Systems, Inc.

# nav2-costmap-2d/1.5.3-1/recipe-sysroot/usr/include/eigen3/Eigen/src/Core/arch/AVX/PacketMath.h:1289:13: error: unused variable 'r' [-Werror=unused-variable]
CXXFLAGS += "-Wno-error=unused-parameter"

# nav2-costmap-2d/1.5.3-1/recipe-sysroot/opt/ros/lyrical/include/rosidl_runtime_cpp/rosidl_runtime_cpp/traits.hpp:132:8: error: 'template<class _Codecvt, class _Elem, class _Wide_alloc, class _Byte_alloc> class std::__cxx11::wstring_convert' is deprecated [-Werror=deprecated-declarations]
CXXFLAGS += "-Wno-error=deprecated-declarations"

# nav2-costmap-2d/1.5.3-1/recipe-sysroot/opt/ros/lyrical/include/rclcpp/rclcpp/exceptions/exceptions.hpp:71:79: error: declaration of 'invalid_index' shadows a member of 'rclcpp::exceptions::InvalidNodeNameError' [-Werror=shadow]
CXXFLAGS += "-Wno-error=shadow"

# nav2-costmap-2d/1.5.3-1/recipe-sysroot/opt/ros/lyrical/include/class_loader/class_loader/meta_object.hpp:59:27: error: 'class class_loader::impl::AbstractMetaObjectBase' has virtual functions and accessible non-virtual destructor [-Werror=non-virtual-dtor]
CXXFLAGS += "-Wno-error=non-virtual-dtor"

# nav2-costmap-2d/1.5.4-1/recipe-sysroot/usr/include/eigen3/Eigen/src/Core/arch/AVX/PacketMath.h:1289:13: error: unused variable 'r' [-Werror=unused-variable]
CXXFLAGS += "-Wno-error=unused-variable"

# nav2-costmap-2d/1.4.2-1/recipe-sysroot/opt/ros/kilted/include/message_filters/message_filters/subscriber.hpp:104:16: error: 'void message_filters::SubscriberBase<NodeType>::subscribe(NodePtr, const std::string&, const rclcpp::QoS&) [with NodeType = rclcpp_lifecycle::LifecycleNode; NodePtr = std::shared_ptr<rclcpp_lifecycle::LifecycleNode>; std::string = std::__cxx11::basic_string<char>]' was hidden [-Werror=overloaded-virtual=]
CXXFLAGS += "-Wno-error=overloaded-virtual"
