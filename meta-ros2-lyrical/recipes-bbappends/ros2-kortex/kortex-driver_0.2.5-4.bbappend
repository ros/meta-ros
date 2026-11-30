# Copyright (c) 2023 Wind River Systems, Inc.

DEPENDS += "kortex-api"

FILESEXTRAPATHS:prepend := "${THISDIR}/${BPN}:"
SRC_URI += "file://use-system-kortex-api.patch"

EXTRA_OECMAKE += "-DKORTEX_API_LIBRARY=${STAGING_LIBDIR}/libKortexApiCpp.a"

# Some files that are built or installed are Apache-2.0 (for example
# include/kortex_driver/hardware_interface.hpp).
LICENSE = "BSD-3-Clause AND Apache-2.0"
