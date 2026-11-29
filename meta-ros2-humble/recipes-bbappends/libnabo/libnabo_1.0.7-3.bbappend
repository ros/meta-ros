# Copyright (c) 2022 Wind River Systems, Inc.

FILES:${PN} += "${libdir}/python3/dist-packages"

# Some files that are built or installed are BSL-1.0 (for example
# nabo/third_party/any.hpp).
LICENSE = "BSD-3-Clause AND BSL-1.0"
