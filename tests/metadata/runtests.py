#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the metadata tests (see run, which calls this, and docs/metadata-tests.md).

  runtests.py                  every test_*.py module here
  runtests.py -k license       only tests whose name matches
  runtests.py test_lyrical     only the named modules, classes or tests
  runtests.py --json FILE      also write {test id: PASSED|FAILED|ERROR|SKIPPED|NOTRUN}
  runtests.py --failfast       stop at the first failure

Tests run cheapest first: a test class with "slow = True" (one that parses
recipes one by one) runs after the others.

Shuts the shared bitbake server down explicitly once the tests are done:
leaving that to interpreter exit can hang.
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import rosmeta  # noqa: E402


def _tests(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from _tests(test)
        else:
            yield test


def main():
    args = sys.argv[1:]
    json_out = None
    if "--json" in args:
        i = args.index("--json")
        json_out = args[i + 1]
        del args[i:i + 2]
    failfast = "--failfast" in args
    if failfast:
        args.remove("--failfast")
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
    tests = sorted(_tests(suite), key=lambda t: bool(getattr(t, "slow", False)))
    suite = unittest.TestSuite(tests)
    statuses = {t.id(): "NOTRUN" for t in tests}
    ok = False
    try:
        result = unittest.TextTestRunner(verbosity=2, failfast=failfast).run(suite)
        ok = result.wasSuccessful()
        # Tests run in order, so the first testsRun ran (failfast stops early)
        statuses.update({t.id(): "PASSED" for t in tests[:result.testsRun]})
        for status, items in (("FAILED", result.failures), ("ERROR", result.errors),
                              ("SKIPPED", result.skipped)):
            statuses.update({t.id(): status for t, _ in items})
        if json_out:
            with open(json_out, "w") as f:
                json.dump(statuses, f, indent=1, sort_keys=True)
    finally:
        rosmeta.close()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(0 if ok else 1)


if __name__ == "__main__":
    main()
