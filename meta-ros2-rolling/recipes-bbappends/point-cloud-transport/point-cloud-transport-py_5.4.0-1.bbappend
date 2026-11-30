# Copyright (c) 2026 Wind River Systems, Inc.

LICENSE = "BSD-3-Clause AND Apache-2.0"

inherit python3targetconfig

# pybind11 strips the modules after linking them:
# ERROR: point-cloud-transport-py-5.4.0-1-r0 do_package: QA Issue: File '/opt/ros/rolling/lib/python3.15/site-packages/point_cloud_transport_py/_codec.cpython-315-aarch64-linux-gnu.so' from point-cloud-transport-py was already stripped, this will prevent future debugging! [already-stripped]
# ERROR: point-cloud-transport-py-5.4.0-1-r0 do_package: QA Issue: File '/opt/ros/rolling/lib/python3.15/site-packages/point_cloud_transport_py/_point_cloud_transport.cpython-315-aarch64-linux-gnu.so' from point-cloud-transport-py was already stripped, this will prevent future debugging! [already-stripped]
INSANE_SKIP:${PN} += "already-stripped"
