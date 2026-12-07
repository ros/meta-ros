#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the metadata tests (see run, which calls this, and docs/metadata-tests.md).

  runtests.py                  every test_*.py module here
  runtests.py -k license       only tests whose name matches
  runtests.py test_lyrical     only the named modules, classes or tests

Shuts the shared bitbake server down explicitly once the tests are done:
leaving that to interpreter exit can hang.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import rosmeta  # noqa: E402


def main():
    args = sys.argv[1:]
    patterns = []
    while "-k" in args:
        i = args.index("-k")
        patterns.append(args[i + 1])
        del args[i:i + 2]
    loader = unittest.TestLoader()
    if patterns:
        loader.testNamePatterns = ["*%s*" % p if "*" not in p else p for p in patterns]
    if args:
        suite = loader.loadTestsFromNames(args)
    else:
        suite = loader.discover(HERE, pattern="test_*.py", top_level_dir=HERE)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    rosmeta.close()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    main()
