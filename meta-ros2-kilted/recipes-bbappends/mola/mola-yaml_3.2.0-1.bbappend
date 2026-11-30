# Copyright (c) 2024 Wind River Systems, Inc.

# package.xml and LICENSE say BSD-3-Clause, but the C++ files say GPL-3.0.
# List both until the maintainers clarify.
LICENSE = "BSD-3-Clause AND GPL-3.0-only"

FILES:${PN}-dev =+ "${ros_libdir}/lib*${SOLIBSDEV}"
