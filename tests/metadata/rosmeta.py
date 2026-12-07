# Copyright (c) 2026 meta-ros contributors
#
# SPDX-License-Identifier: MIT
"""Shared bitbake session for the meta-ros metadata tests.

The tests parse the metadata the way bitbake does, through tinfoil, and check
properties a build depends on, without building anything. They must run inside
an initialized bitbake build directory (source oe-init-build-env) whose
bblayers.conf includes one ROS distro layer, e.g. meta-ros2-lyrical; see
docs/metadata-tests.md.

One tinfoil session is shared by every test module; runtests.py closes it.

ROS_METADATA_TEST_PRINT_KEYS=1 prints each new problem as a line for
known-issues/<ROS_DISTRO>.txt (see known_issues()).

ROS_METADATA_TEST_SCOPE, if set, is a space-separated list of recipe files:
tests that check recipes one by one then check only those. Tests of global
properties (dependency resolution, configuration) always check everything.
scripts/mutate-metadata.py uses it to test only what a mutant affects.
"""
import os
import re
import shutil
import sys

_session = None
_parsed = {}


def _bitbake_lib():
    bitbake = shutil.which("bitbake")
    if not bitbake:
        raise RuntimeError("bitbake is not in PATH: source oe-init-build-env first")
    return os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(bitbake))), "lib")


def session():
    """The prepared tinfoil session (recipes parsed), created on first use."""
    global _session
    if _session is None:
        sys.path.insert(0, _bitbake_lib())
        import bb.tinfoil
        tinfoil = bb.tinfoil.Tinfoil(tracking=False)
        tinfoil.prepare(quiet=2)
        _session = tinfoil
        corebase = tinfoil.config_data.getVar("COREBASE")
        sys.path.insert(0, os.path.join(corebase, "meta", "lib"))
    return _session


def close():
    """Shut the bitbake server down. tests/metadata/runtests.py calls this."""
    global _session
    if _session is not None:
        _session.shutdown()
        _session = None
        _parsed.clear()


def config():
    return session().config_data


def getvar(name):
    return config().getVar(name)


def ros_distro():
    return getvar("ROS_DISTRO")


def layer_dirs():
    return [os.path.realpath(p) for p in (getvar("BBLAYERS") or "").split()]


def distro_layer():
    """Directory of the configured ROS distro layer, e.g. .../meta-ros2-lyrical."""
    pattern = re.compile(r"meta-ros[12]-%s$" % re.escape(ros_distro() or ""))
    for path in layer_dirs():
        if pattern.search(path):
            return path
    raise RuntimeError("no meta-ros{1,2}-%s layer in BBLAYERS" % ros_distro())


def meta_ros_dir():
    return os.path.dirname(distro_layer())


def in_dir(path, directory):
    return os.path.realpath(path).startswith(directory.rstrip("/") + "/")


def realfn(fn):
    """The recipe file of a (possibly virtual:native:...) recipe id."""
    return fn.split(":")[-1]


def scope():
    """Recipe files named by ROS_METADATA_TEST_SCOPE, or None (everything)."""
    value = os.environ.get("ROS_METADATA_TEST_SCOPE")
    if value is None:
        return None
    return {os.path.realpath(f) for f in value.split()}


def recipecache():
    return session().cooker.recipecaches[""]


def recipe_ids():
    """{recipe id: pn} of every recipe that isn't skipped."""
    return dict(recipecache().pkg_fn)


def skipped():
    """{recipe file: skip reason} of every skipped recipe."""
    return {fn: info.skipreason for fn, info in session().get_skipped_recipes().items()}


_appends = {}
_all_appends = None


def appends(fn):
    """The bbappends applied to a recipe, matched as bitbake's
    CookerCollectFiles.get_file_appends() does (one IPC call in all, rather
    than one per recipe)."""
    global _all_appends
    real = realfn(fn)
    if real not in _appends:
        if _all_appends is None:
            _all_appends = list(session().run_command("getAllAppends", ""))
        base = os.path.basename(real)
        _appends[real] = [path for name, path in _all_appends
                          if name == base or ("%" in name and name.startswith(base[:name.index("%")]))]
    return _appends[real]


_distro_ids = {}


def distro_recipe_ids(in_scope=True, include_skipped=False):
    """{recipe file: [recipe ids]} for the recipes the distro layer owns or
    appends to, with one id per variant (e.g. virtual:native:<file>), and
    only the variants that aren't skipped (unless include_skipped). With
    in_scope, limited by ROS_METADATA_TEST_SCOPE."""
    key = (in_scope, include_skipped)
    if key not in _distro_ids:
        layer = distro_layer()
        limit = scope() if in_scope else None
        ids = list(recipe_ids())
        if include_skipped:
            ids += list(skipped())
        result = {}
        for fn in sorted(ids, key=lambda f: (f.count(":"), f)):
            real = realfn(fn)
            if limit is not None and real not in limit:
                continue
            if real in result or in_dir(real, layer) or any(in_dir(a, layer) for a in appends(real)):
                result.setdefault(real, []).append(fn)
        _distro_ids[key] = result
    return {real: list(fns) for real, fns in _distro_ids[key].items()}


def distro_recipes(in_scope=True, include_skipped=False):
    """{recipe file: one recipe id} (the target variant, when it isn't
    skipped) for the recipes distro_recipe_ids() returns."""
    return {real: fns[0] for real, fns in distro_recipe_ids(in_scope, include_skipped).items()}


def parse(fn):
    """The parsed datastore of a recipe id, bbappends applied. Cached."""
    if fn not in _parsed:
        _parsed[fn] = session().parse_recipe_file(fn)
    return _parsed[fn]


def short(path):
    """A path relative to the meta-ros checkout, for messages."""
    base = meta_ros_dir() + "/"
    return path[len(base):] if path.startswith(base) else path


def failures(items, limit=40):
    """A test-failure message listing items, at most limit of them."""
    items = sorted(items)
    text = "\n  ".join(items[:limit])
    if len(items) > limit:
        text += "\n  ... and %d more" % (len(items) - limit)
    return "%d problem(s):\n  %s" % (len(items), text)


def known_issues(test):
    """{key: reason} recorded for a test in known-issues/<ROS_DISTRO>.txt.

    Each line there is "<test method> <key> [# why]": a problem that already
    existed when the test was written. The test doesn't fail for it, so that
    new problems still make it fail; and it does fail once the problem is
    fixed, so the entry is removed and can't come back unnoticed."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "known-issues",
                        "%s.txt" % ros_distro())
    issues = {}
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                line, _, why = line.partition("#")
                words = line.split()
                if len(words) == 2 and words[0] == test:
                    issues[words[1]] = why.strip()
    return issues


class MetadataTest:
    """Mixin for unittest.TestCase: check() fails with only new problems."""

    longMessage = False

    def check(self, problems, what="problem"):
        """problems: {stable key: message}. Fails for any problem that isn't a
        known issue of this test, and, when everything is in scope, for any
        known issue that no longer occurs."""
        test = self._testMethodName
        known = known_issues(test)
        new = [msg for key, msg in problems.items() if key not in known]
        if os.environ.get("ROS_METADATA_TEST_PRINT_KEYS"):
            for key in sorted(problems):
                if key not in known:
                    print("%s %s" % (test, key), file=sys.stderr)
        fixed = []
        if scope() is None:
            fixed = ["%s %s" % (test, key) for key in known if key not in problems]
        message = []
        if new:
            message.append(failures(new).replace("problem", what, 1))
        if fixed:
            message.append("fixed, so remove from tests/metadata/known-issues/%s.txt: %s"
                           % (ros_distro(), failures(fixed)))
        if message:
            self.fail("\n".join(message))
