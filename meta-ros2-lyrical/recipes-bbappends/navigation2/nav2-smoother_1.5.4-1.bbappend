# Copyright (c) 2026 Wind River Systems, Inc.

# nav2-smoother/1.5.1-1/recipe-sysroot/opt/ros/lyrical/include/rosidl_runtime_cpp/rosidl_runtime_cpp/traits.hpp:132:8: error: 'template<class _Codecvt, class _Elem, class _Wide_alloc, class _Byte_alloc> class std::__cxx11::wstring_convert' is deprecated [-Werror=deprecated-declarations]
CXXFLAGS += "-Wno-error=deprecated-declarations"

# nav2-smoother/1.5.1-1/recipe-sysroot/opt/ros/lyrical/include/rclcpp/rclcpp/exceptions/exceptions.hpp:71:79: error: declaration of 'invalid_index' shadows a member of 'rclcpp::exceptions::InvalidNodeNameError' [-Werror=shadow]
CXXFLAGS += "-Wno-error=shadow"

# nav2-smoother/1.5.1-1/recipe-sysroot/opt/ros/lyrical/include/class_loader/class_loader/meta_object.hpp:59:27: error: 'class class_loader::impl::AbstractMetaObjectBase' has virtual functions and accessible non-virtual destructor [-Werror=non-virtual-dtor]
CXXFLAGS += "-Wno-error=non-virtual-dtor"

# nav2-smoother/1.5.1-1/recipe-sysroot/usr/include/eigen3/Eigen/src/Core/MathFunctions.h:1666:13: error: potential null pointer dereference [-Werror=null-dereference]
CXXFLAGS += "-Wno-error=null-dereference"

# nav2-smoother/1.5.2-2/recipe-sysroot/usr/include/eigen3/Eigen/src/Core/products/TriangularMatrixVector.h:332:12: error: 'result' may be used uninitialized [-Werror=maybe-uninitialized]
CXXFLAGS += "-Wno-error=maybe-uninitialized"

# nav2-smoother/1.5.4-1/temp/log.do_compile.1285972:/ala-lpggp31/rwoolley/pr1922/build/build/tmp/work/x86-64-v3-poky-linux/nav2-smoother/1.5.4-1/recipe-sysroot/usr/include/eigen3/Eigen/src/Core/arch/AVX/PacketMath.h:1289:13: error: unused variable 'r' [-Werror=unused-variable]
CXXFLAGS += "-Wno-error=unused-variable"
