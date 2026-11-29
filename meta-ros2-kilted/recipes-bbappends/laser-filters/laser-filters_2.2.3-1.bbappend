# Copyright (c) 2021 LG Electronics, Inc.

# Some files that are built or installed are BSD-2-Clause (for example
# include/laser_filters/scan_blob_filter.h).
LICENSE = "BSD-3-Clause AND BSD-2-Clause"

DEPENDS += " \
    ament-cmake \
    ament-cmake-core \
    ament-cmake-libraries \
    ament-cmake-export-definitions \
    ament-cmake-export-include-directories \
    ament-cmake-export-interfaces \
    ament-cmake-export-libraries \
    ament-cmake-export-link-flags \
    ament-cmake-export-targets \
    ament-cmake-gen-version-h \
    ament-cmake-python \
    ament-cmake-target-dependencies \
    ament-cmake-include-directories \
    ament-cmake-test \
    ament-cmake-version \
    ament-package-native \
    eigen3-cmake-module \
    python3-catkin-pkg-native \
    rosidl-typesupport-introspection-c \
    rosidl-typesupport-introspection-cpp \
    rosidl-typesupport-c \
    rosidl-runtime-cpp \
"
