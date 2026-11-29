# Copyright (c) 2026 Wind River Systems, Inc.

FILESEXTRAPATHS:prepend := "${THISDIR}/${BPN}:"
SRC_URI += "file://use-cmake-targets.patch"

# package.xml and the license file say LGPL-3.0, but the C++ file headers
# say GPL-3.0-or-later. List both until the maintainers clarify.
LICENSE = "LGPL-3.0-only AND GPL-3.0-or-later"
