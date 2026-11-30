# Copyright (c) 2026 Wind River Systems, Inc.

# The package's own license file and headers say GPL-3.0, without "or any later
# version". It also builds its bundled ouster-sdk and links it statically:
#   BSD-3-Clause: ouster-sdk, zpng
#   BSD-2-Clause: ouster_pcap's ip_reassembler (from libtins)
#   BSL-1.0: jsoncons, optional-lite
#   MIT: nmea, spdlog, fmt, parts of jsoncons
# jsoncons' unicode_traits.hpp also has a short Unicode, Inc. notice that has
# no matching SPDX identifier.
LICENSE = "BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND GPL-3.0-only AND MIT"
