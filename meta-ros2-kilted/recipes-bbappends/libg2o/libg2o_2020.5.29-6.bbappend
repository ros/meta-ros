# Copyright (c) 2020 LG Electronics, Inc.

# package.xml declares "BSD" but the default build also includes
# g2o_incremental (GPL-3.0-or-later), the CSparse solver
# (LGPL-2.1-or-later and LGPL-3.0-or-later) and the autodiff headers
# (BSD-3-Clause), so all are listed.
LICENSE = "BSD-2-Clause AND BSD-3-Clause AND GPL-3.0-or-later AND LGPL-2.1-or-later AND LGPL-3.0-or-later"

PACKAGECONFIG ?= "${@bb.utils.filter('DISTRO_FEATURES', 'opengl', d)}"
PACKAGECONFIG[opengl] = "-DG2O_USE_OPENGL=ON,-DG2O_USE_OPENGL=OFF,libglu"

DEPENDS_TO_REMOVE = "${@bb.utils.contains('PACKAGECONFIG', 'opengl', '', 'mesa libglu', d)}"
DEPENDS:remove = "${DEPENDS_TO_REMOVE}"
RDEPENDS:${PN}:remove = "${DEPENDS_TO_REMOVE}"

# Don't try to read /proc/cpuinfo as we're cross-compling
EXTRA_OECMAKE += " \
    -DDO_SSE_AUTODETECT=OFF \
    ${@bb.utils.contains("TARGET_CC_ARCH", "-msse2", "", "-DDISABLE_SSE2=ON", d)} \
    ${@bb.utils.contains("TARGET_CC_ARCH", "-msse3", "", "-DDISABLE_SSE3=ON", d)} \
    ${@bb.utils.contains("TARGET_CC_ARCH", "-msse4.1", "", "-DDISABLE_SSE4_1=ON", d)} \
    ${@bb.utils.contains("TARGET_CC_ARCH", "-msse4.2", "", "-DDISABLE_SSE4_2=ON", d)} \
    ${@bb.utils.contains("TARGET_CC_ARCH", "-msse4.A", "", "-DDISABLE_SSE4_A=ON", d)} \
"

# non -dev/-dbg/nativesdk- package libg2o contains symlink .so '/usr/lib/libg2o_stuff.so'
FILES:${PN}-dev += " \
    ${ros_libdir}/libg2o*.so \
"

# ERROR: libg2o-2020.5.29-5-r0 do_package_qa: QA Issue: File /opt/ros/rolling/bin/g2o in package libg2o contains reference to TMPDIR [buildpaths]
# ERROR: libg2o-2020.5.29-5-r0 do_package_qa: QA Issue: File /opt/ros/rolling/lib/libg2o_cli.so.0.1.0 in package libg2o contains reference to TMPDIR [buildpaths]
FILESEXTRAPATHS:prepend := "${THISDIR}/${BPN}:"
SRC_URI += "file://remove-build-paths.patch"

# ERROR: libg2o-2020.5.29-5-r0 do_package_qa: QA Issue: File /opt/ros/rolling/lib/cmake/g2o/g2oTargets.cmake in package libg2o contains reference to TMPDIR [buildpaths]
# ERROR: libg2o-2020.5.29-5-r0 do_package_qa: QA Issue: File /opt/ros/rolling/include/g2o/config.h in package libg2o-dev contains reference to TMPDIR [buildpaths]
do_install:append() {
    sed -i -e "s#${RECIPE_SYSROOT}##g" ${D}${ros_libdir}/cmake/g2o/g2oTargets.cmake
    sed -i -e "s#${S}##g" ${D}${ros_includedir}/g2o/config.h
}
