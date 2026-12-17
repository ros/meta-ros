# Copyright (c) 2023-2026 Wind River Systems, Inc.

ROS_BUILD_DEPENDS += "matio"

ROS_EXEC_DEPENDS:remove = "${ROS_UNRESOLVED_DEP-simde}"

inherit python3native

# CMake Error at recipe-sysroot/opt/ros/lyrical/share/cmake/jrl-cmakemodules/v2/modules/jrl.cmake:2053 (find_package):
#   Could not find a package configuration file provided by "tsl-robin-map"
# nanobind needs robin-map when it is built with nanobind_add_module() but python3-nanobind doesn't depend on it.
DEPENDS += "robin-map"

EXTRA_OECMAKE += "-DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -DBUILD_PYTHON_INTERFACE=ON"

# CMake Error at recipe-sysroot/usr/lib/cmake/nanobind/nanobind-config.cmake:143 (add_library):
#   Cannot find source file: recipe-sysroot/usr/lib/cmake/include/nanobind/make_iterator.h
# python3-nanobind copies nanobind-config.cmake to ${libdir}/cmake/nanobind, but the file finds the nanobind
# sources relative to its own location. Use the config in the python package instead.
EXTRA_OECMAKE += "-Dnanobind_DIR=${STAGING_LIBDIR}/${PYTHON_DIR}/site-packages/nanobind/cmake"

# ERROR: proxsuite-0.3.6-2-r0 do_package: QA Issue: proxsuite: Files/directories were installed but not shipped in any package:
#   /usr/share/ament_index
#   /usr/share/ament_index/resource_index
#   /usr/share/ament_index/resource_index/packages
#   /usr/share/ament_index/resource_index/packages/proxsuite
# Please set FILES such that these items are packaged. Alternatively if they are unneeded, avoid installing them or delete them within do_install.
# proxsuite: 4 installed and not shipped files. [installed-vs-shipped]
FILES:${PN}:prepend = " \
    ${datadir}/ament_index \
"

LICENSE = "BSD-2-Clause"

# ERROR: proxsuite-0.8.3-1-r0 do_package: QA Issue: File '/opt/ros/lyrical/lib/python3.14/site-packages/proxsuite/proxsuite_pywrap.cpython-314-x86_64-linux-gnu.so' from proxsuite was already stripped, this will prevent future debugging! [already-stripped]
INSANE_SKIP:${PN} += "already-stripped"
