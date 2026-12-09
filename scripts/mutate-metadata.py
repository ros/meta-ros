#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Mutation testing of a ROS distro layer's hand-written metadata.

Do the metadata tests (tests/metadata) notice when the metadata breaks? Each
mutant deletes one statement (an assignment, inherit, require or function)
from a hand-written file of the distro layer: a bbappend, a hand-written
recipe, a class or a conf/ros-distro include. For each, one at a time:

  1. Parse the mutated metadata and compare what it affects with the
     unmutated parse. If nothing changed, the mutant is equivalent: the
     statement does nothing here, and there is nothing to test.
  2. Otherwise run the tests, limited to the recipes the mutant affects
     (ROS_METADATA_TEST_SCOPE) for a bbappend or recipe, and all of them for
     a class or conf file.
  3. Restore the file.

Outcomes:

  killed        a test failed: the tests notice this break
  survived      every test passed: a missing test, unless triaged as a gap
  equivalent    the parsed metadata didn't change
  parse-error   bitbake couldn't parse the mutated metadata: caught, but by
                bitbake, not a test
  error         the tests didn't run; see the log

A survived mutant is either a missing test (write one that fails with the
mutant and passes without it, then rerun it with --only) or a known gap: a
statement whose effect only a build shows, e.g. a DEPENDS a compile needs.
Record gaps in tests/metadata/mutants/<distro>.txt as "<id> gap # why" lines,
or "kind:<kind> gap # why" for every mutant of a kind (see --list), and
equivalents worth keeping as "<id> equivalent # why".

Run inside a bitbake build directory (source oe-init-build-env) set up for
the distro layer, as for tests/metadata/run, with the files to mutate
committed: they are edited in place and restored, and an interrupted run is
undone with "git checkout -- <file>". See docs/mutation-testing.md.

  scripts/mutate-metadata.py --list                  the mutants
  scripts/mutate-metadata.py --grep '^LICENSE' --sample 20
  scripts/mutate-metadata.py --per-kind 4             a few of every kind
  scripts/mutate-metadata.py --files 'meta-ros2-lyrical/recipes-bbappends/rclcpp/*'
  scripts/mutate-metadata.py --only ID [ID ...]

Logs and report.md go to $BUILDDIR/mutate/.
"""
import argparse
import fnmatch
import glob
import hashlib
import json
import os
import random
import re
import signal
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, "tests", "metadata")
KILLED = ("killed", "parse-error")

# Variables left out of the comparison: they differ between two parses of
# the same metadata, or only say which files were parsed
VOLATILE = {"BB_TASKHASH", "BBINCLUDED", "FILE"}
# Recipes whose datastores a conf or class mutant is compared by, besides
# every recipe's dependencies, packages and inherits, and any recipe the
# deleted statement names
PROBES = ("packagegroup-ros-world-{distro}", "packagegroup-ros2-{distro}-supported",
          "packagegroup-ros2-dev", "ros2-image-sdktest")


def log(msg):
    print(msg, flush=True)


# --- statements and mutants ------------------------------------------------

FUNC_START = re.compile(r"^(python\s+)?(fakeroot\s+)?[\w${}:.+-]*\s*\(\)\s*\{\s*$|^python\s*\{\s*$")


def statements(text):
    """[(first line, last line, text)] of the logical statements in a bitbake
    file: assignments with their continuation lines, functions, and single
    lines such as inherit. Comments and blank lines aren't statements."""
    lines = text.split("\n")
    result = []
    i = 0
    while i < len(lines):
        line = lines[i]
        start = i
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        if FUNC_START.match(line):
            while i < len(lines) and lines[i].rstrip() != "}":
                i += 1
        elif line.startswith("def "):
            i += 1
            while i < len(lines) and (not lines[i].strip() or lines[i][0] in " \t"):
                i += 1
            i -= 1
            while i > start and not lines[i].strip():
                i -= 1
        else:
            while lines[i].rstrip().endswith("\\") and i + 1 < len(lines):
                i += 1
        result.append((start + 1, i + 1, "\n".join(lines[start:i + 1])))
        i += 1
    return result


def kind(statement):
    """What a statement sets, for the report: LICENSE, SRC_URI, inherit, ..."""
    first = statement.split("\n")[0].strip()
    m = re.match(r"(inherit|require|include|python|def|addtask|deltask|export)\b", first)
    if m:
        return m.group(1)
    m = re.match(r"([A-Za-z_][\w${}-]*)", first)
    name = m.group(1) if m else first[:20]
    if "()" in first:
        return "function"
    if first.startswith("RDEPENDS:${PN}:remove") and "contains('ROS_WORLD_SKIP_GROUPS'" in first:
        return "skip-group-remove"
    if name.startswith("ROS_UNRESOLVED_DEP-"):
        return "ROS_UNRESOLVED_DEP"
    if name.startswith("ROS_SUPERFLORE_GENERATED_ARCH_SPECIFIC"):
        return "ROS_SUPERFLORE_GENERATED_ARCH_SPECIFIC"
    if name.startswith("ROS_SUPERFLORE_GENERATED_WORLD_PACKAGES_DEPENDING_ON_"):
        return "ROS_SUPERFLORE_GENERATED_WORLD_PACKAGES_DEPENDING_ON"
    if name.startswith(("PREFERRED_VERSION_", "PREFERRED_PROVIDER_")):
        return name.split("_")[0] + "_" + name.split("_")[1]
    if name.startswith("SRCREV"):
        return "SRCREV"
    return name


def default_files(distro):
    layers = [d for d in glob.glob(os.path.join(ROOT, "meta-ros*-%s" % distro)) if os.path.isdir(d)]
    files = []
    for layer in layers:
        rel = os.path.relpath(layer, ROOT)
        for pattern in ("recipes-*/**/*.bbappend", "recipes-*/**/*.bb", "classes/*.bbclass",
                        "conf/layer.conf", "conf/ros-distro/include/%s/*.inc" % distro):
            files += [os.path.relpath(f, ROOT) for f in glob.glob(os.path.join(ROOT, rel, pattern), recursive=True)]
    return sorted(set(files))


def mutants(files):
    """Every mutant of the files: {id: mutant}. An id is the file and a hash
    of the statement, so it survives edits elsewhere in the file."""
    result = {}
    for path in files:
        with open(os.path.join(ROOT, path)) as f:
            text = f.read()
        seen = {}
        for first, last, stmt in statements(text):
            digest = hashlib.sha1(" ".join(stmt.split()).encode()).hexdigest()[:8]
            n = seen[digest] = seen.get(digest, 0) + 1
            mid = "%s@%s" % (path, digest) + ("~%d" % n if n > 1 else "")
            result[mid] = {"id": mid, "file": path, "first": first, "last": last,
                           "statement": stmt, "kind": kind(stmt)}
    return result


def mutated_text(text, m):
    lines = text.split("\n")
    del lines[m["first"] - 1:m["last"]]
    return "\n".join(lines)


def is_local(path):
    """Whether a mutant of this file only affects the recipes it is for."""
    return path.endswith((".bbappend", ".bb"))


def triaged(triage, m):
    """(status, why) for a mutant: its own line, else its kind's, else None."""
    return triage.get(m["id"]) or triage.get("kind:" + m["kind"])


def read_triage(distro):
    path = os.path.join(TESTS, "mutants", "%s.txt" % distro)
    triage = {}
    if os.path.exists(path):
        with open(path) as f:
            for number, line in enumerate(f, 1):
                line, _, why = line.partition("#")
                words = line.split()
                if not words:
                    continue
                if len(words) != 2 or words[1] not in ("gap", "equivalent"):
                    sys.exit("%s:%d: expected '<mutant id or kind:KIND> gap|equivalent  # why', got %r"
                             % (path, number, line.strip()))
                triage[words[0]] = (words[1], why.strip())
    return triage


# --- fingerprints (run in a child process: bitbake allows one server) -------

# Variables that differ between two parses of the same metadata (the clock,
# the process, its log files), pinned before a datastore is compared, so that
# everything expanded from them compares equal too
PINNED = {"DATETIME": "20000101000000", "DATE": "20000101", "TIME": "000000", "PID": "0",
          "BB_CONSOLELOG": "", "LOGFIFO": "", "BB_DEFAULT_EVENTLOG": "", "BB_CMDLINE": "",
          "BB_ORIGENV": ""}


def _same(d, key, config_value):
    """Whether a recipe's variable is what the configuration gives it:
    the same expression, or one that expands to the same value there (a
    recipe setting ROS_DISTRO = "lyrical" where the configuration computes
    it). Never expanded in the configuration itself: expanding some
    variables there (SRCPV) changes how the server parses recipes."""
    value = d.getVar(key, False)
    if value == config_value:
        return True
    try:
        return d.expand(str(config_value)) == d.getVar(key)
    except Exception:  # noqa: BLE001 - compared as different
        return False


def datastore_digest(d, config=None):
    """A digest of every variable of a datastore, expanded, with its flags.
    Values compare as sorted words: some are built from Python sets, whose
    order differs from one process to the next. With config ({name: value}
    of the configuration), only the variables the recipe sets or changes:
    a configuration variable counts through what it changes in recipes,
    and one a recipe sets to the value it has anyway doesn't count."""
    for key, value in PINNED.items():
        d.setVar(key, value)
    items = []
    for key in sorted(d.keys()):
        if key.startswith("__") or key in VOLATILE:
            continue
        if config is not None and key in config and _same(d, key, config[key]):
            continue
        try:
            value = d.getVar(key)
        except Exception as e:  # noqa: BLE001 - an expansion error is a value too
            value = "<%s>" % type(e).__name__
        flags = d.getVarFlags(key, internalflags=False) or {}
        flags = sorted((f, " ".join(sorted(str(v).split())))
                       for f, v in flags.items() if f not in ("filename", "lineno"))
        items.append((key, " ".join(sorted(str(value).split())), flags))
    return hashlib.sha256(repr(items).encode()).hexdigest()


def fingerprint(spec):
    """{what: digest} of what the mutants in spec can affect. spec: {"local":
    [recipe files], "global": bool, "names": [recipe names]}."""
    sys.path.insert(0, TESTS)
    import rosmeta
    result = {}
    tinfoil = rosmeta.session()
    ids = {}
    for fn in list(rosmeta.recipe_ids()) + list(rosmeta.skipped()):
        ids.setdefault(rosmeta.realfn(fn), []).append(fn)
    # A skip reason can list a Python set, in a different order each process
    skipped = {fn: " ".join(sorted(re.findall(r"[^\s'\"]+", str(why))))
               for fn, why in rosmeta.skipped().items()}
    pns = {}
    for fn, pn in sorted(rosmeta.recipe_ids().items(), key=lambda i: (i[0].count(":"), i[0])):
        pns.setdefault(pn, fn)
    for real in spec.get("local", []):
        for fn in sorted(ids.get(real, [])):
            result[fn] = "%s %s" % (datastore_digest(tinfoil.parse_recipe_file(fn)), skipped.get(fn, ""))
    if spec.get("global"):
        import test_distro_layer
        world = test_distro_layer.world_data()
        rc = rosmeta.recipecache()
        for fn, r in world["recipes"].items():
            r["inherits"] = [os.path.basename(c) for c in rc.inherits.get(fn, ())]
            r["pv"] = rc.pkg_pepvpr.get(fn)
        world["skipped"] = skipped
        result["world"] = hashlib.sha256(json.dumps(world, sort_keys=True).encode()).hexdigest()
    if spec.get("names"):
        config = {}
        cd = rosmeta.config()
        for key in cd.keys():
            if not key.startswith("__"):
                try:
                    config[key] = cd.getVar(key, False)
                except Exception:  # noqa: BLE001 - compared as different
                    pass
    for var in spec.get("config", []):
        cd = rosmeta.config()
        # Unexpanded: expanding some variables in the configuration changes
        # how the server parses recipes afterwards (see _same)
        result["config " + var] = hashlib.sha256(repr(
            (cd.getVar(var, False), sorted((cd.getVarFlags(var, internalflags=False) or {}).items()))
        ).encode()).hexdigest()
    for name in spec.get("names", []):
        if name in pns:
            result["recipe " + name] = datastore_digest(tinfoil.parse_recipe_file(pns[name]), config)
    rosmeta.close()
    return result


# --- running ----------------------------------------------------------------

def run(cmd, logfile, env=None):
    with open(logfile, "a") as f:
        f.write("$ %s\n" % " ".join(cmd))
        f.flush()
        return subprocess.run(cmd, cwd=os.environ["BUILDDIR"], env=env, stdout=f,
                              stderr=subprocess.STDOUT).returncode


def child_fingerprint(spec, logfile, out):
    env = dict(os.environ, MUTATE_SPEC=json.dumps(spec))
    rc = run([sys.executable, os.path.abspath(__file__), "--fingerprint", out], logfile, env)
    if rc != 0:
        return None
    with open(out) as f:
        return json.load(f)


def child_tests(scope, logfile, out, all_tests=False):
    env = dict(os.environ)
    env.pop("ROS_METADATA_TEST_SCOPE", None)
    if scope is not None:
        env["ROS_METADATA_TEST_SCOPE"] = " ".join(scope)
    if os.path.exists(out):
        os.unlink(out)
    rc = run([sys.executable, os.path.join(TESTS, "runtests.py"), "--json", out]
             + ([] if all_tests else ["--failfast"]), logfile, env)
    results = {}
    if os.path.exists(out):
        with open(out) as f:
            results = json.load(f)
    return rc, results


def affected(m, appends_of):
    """The recipe files a bbappend or recipe mutant affects."""
    path = os.path.join(ROOT, m["file"])
    if m["file"].endswith(".bb"):
        return [os.path.realpath(path)]
    return appends_of.get(os.path.realpath(path), [])


def named_recipes(statement, pns):
    """Recipe names a statement mentions (pn-x, SKIP_RECIPE[x], values)."""
    words = set(re.findall(r"[a-z0-9][a-z0-9+.-]*[a-z0-9+]", statement))
    return sorted(w for w in words if w in pns)


def setup(distro, selected):
    """Map bbappends to recipes, and fingerprint the unmutated metadata."""
    sys.path.insert(0, TESTS)
    import rosmeta
    appends_of = {}
    for real in set(rosmeta.realfn(f) for f in list(rosmeta.recipe_ids()) + list(rosmeta.skipped())):
        for a in rosmeta.appends(real):
            appends_of.setdefault(os.path.realpath(a), []).append(real)
    pns = set(rosmeta.recipe_ids().values())
    actual = rosmeta.ros_distro()
    rosmeta.close()
    if actual != distro:
        sys.exit("the build directory is set up for ROS_DISTRO %r, not %r" % (actual, distro))
    return appends_of, pns


def mutant_spec(m, appends_of, pns, distro):
    if is_local(m["file"]):
        return {"local": sorted(affected(m, appends_of))}
    probes = [p.format(distro=distro) for p in PROBES]
    spec = {"global": True, "names": sorted(set(probes + named_recipes(m["statement"], pns)) & pns)}
    if m["file"].endswith("conf/layer.conf"):
        # Read by the cooker (layer priority, version, series, dependencies),
        # never by a recipe: compare the variable itself
        assigned = re.match(r"\s*([A-Za-z_][\w${}.-]*)\s*(?:\[[^]]*\])?\s*[?:+.]*=", m["statement"])
        if assigned:
            spec["config"] = [assigned.group(1)]
    return spec


def relevant(baseline, spec):
    """The entries of the baseline fingerprint that a mutant's covers."""
    local = set(spec.get("local", []))
    keys = ({"recipe " + n for n in spec.get("names", [])} | {"config " + v for v in spec.get("config", [])}
            | ({"world"} if spec.get("global") else set()))
    return {k: v for k, v in baseline.items() if k.split(":")[-1] in local or k in keys}


def classify(rc, results):
    failed = sorted(t for t, s in results.items() if s in ("FAILED", "ERROR"))
    if not results:
        return "error", failed
    return ("killed" if failed or rc else "survived"), failed


def verdict(outcome, triage, own):
    """own: the triage is the mutant's own line, not its kind's."""
    status = triage[0] if triage else None
    if outcome == "survived":
        # equivalent: the parse differs, but in nothing a task depends on
        return {"gap": "known gap", "equivalent": "known equivalent"}.get(status, "MISSED")
    if outcome == "equivalent":
        return "" if status in (None, "equivalent") or not own else "triaged %s, but equivalent" % status
    if outcome in KILLED and status and own:
        return "triaged %s, but caught: update the triage" % status
    return ""


class Restore:
    """Restores the mutated file, also on SIGINT/SIGTERM."""

    def __init__(self, path, text):
        self.path, self.text = path, text

    def __enter__(self):
        self.old = {s: signal.signal(s, self._signal) for s in (signal.SIGINT, signal.SIGTERM)}
        return self

    def _signal(self, signum, frame):
        self.restore()
        sys.exit("interrupted; %s restored" % self.path)

    def restore(self):
        with open(self.path, "w") as f:
            f.write(self.text)

    def __exit__(self, *exc):
        self.restore()
        for s, h in self.old.items():
            signal.signal(s, h)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--distro", default="lyrical")
    ap.add_argument("--files", nargs="+", metavar="GLOB",
                    help="files to mutate, relative to the meta-ros checkout (default: the distro "
                         "layer's bbappends, hand-written recipes, classes and conf files)")
    ap.add_argument("--grep", metavar="REGEX", help="only mutants deleting a statement that matches")
    ap.add_argument("--kind", nargs="+", help="only mutants of these kinds (see --list)")
    ap.add_argument("--only", nargs="+", metavar="ID")
    ap.add_argument("--sample", type=int, metavar="N", help="a random sample of N of the mutants")
    ap.add_argument("--per-kind", type=int, metavar="N",
                    help="a random sample of at most N mutants of each kind")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--untriaged", action="store_true", help="skip mutants already triaged")
    ap.add_argument("--list", action="store_true", help="list the mutants and exit")
    ap.add_argument("--all-tests", action="store_true",
                    help="run every test on each mutant, not only up to the first failure")
    ap.add_argument("--no-baseline-tests", action="store_true",
                    help="trust that the unmutated tests pass")
    ap.add_argument("--fingerprint", metavar="OUT", help=argparse.SUPPRESS)
    args = ap.parse_args()

    if args.fingerprint:
        # Exit without waiting for bitbake: that can hang after an error
        status = 1
        try:
            result = fingerprint(json.loads(os.environ["MUTATE_SPEC"]))
            with open(args.fingerprint, "w") as f:
                json.dump(result, f)
            status = 0
        except BaseException:  # noqa: BLE001 - reported, then exit
            import traceback
            traceback.print_exc()
        finally:
            sys.path.insert(0, TESTS)
            import rosmeta
            rosmeta.close()
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(status)

    files = default_files(args.distro)
    if args.files:
        files = sorted({f for f in files if any(fnmatch.fnmatch(f, g) for g in args.files)} |
                       {f for g in args.files for f in [g] if os.path.isfile(os.path.join(ROOT, g))})
    if not files:
        sys.exit("no files to mutate")
    all_mutants = mutants(files)
    triage = read_triage(args.distro)
    selected = list(all_mutants.values())
    if args.only:
        unknown = set(args.only) - set(all_mutants)
        if unknown:
            sys.exit("unknown mutant(s): %s" % ", ".join(sorted(unknown)))
        selected = [all_mutants[i] for i in args.only]
    if args.grep:
        selected = [m for m in selected if re.search(args.grep, m["statement"], re.MULTILINE)]
    if args.kind:
        selected = [m for m in selected if m["kind"] in args.kind]
    if args.untriaged:
        selected = [m for m in selected if not triaged(triage, m)]
    if args.per_kind:
        by_kind = {}
        for m in selected:
            by_kind.setdefault(m["kind"], []).append(m)
        rng = random.Random(args.seed)
        selected = sorted((m for ms in by_kind.values()
                           for m in (rng.sample(ms, args.per_kind) if len(ms) > args.per_kind else ms)),
                          key=lambda m: m["id"])
    if args.sample and args.sample < len(selected):
        selected = sorted(random.Random(args.seed).sample(selected, args.sample), key=lambda m: m["id"])
    if args.list:
        for m in selected:
            log("%-80s %-20s %s" % (m["id"], m["kind"], m["statement"].split("\n")[0][:60]))
        log("%d mutants" % len(selected))
        return
    if "BUILDDIR" not in os.environ:
        sys.exit("source oe-init-build-env first")

    dirty = subprocess.run(["git", "status", "--porcelain", "--"] + sorted({m["file"] for m in selected}),
                           cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if dirty:
        sys.exit("commit or stash these first; they are mutated in place:\n" + dirty)

    work = os.path.join(os.environ["BUILDDIR"], "mutate", args.distro)
    os.makedirs(work, exist_ok=True)
    for f in glob.glob(os.path.join(work, "*")):
        if os.path.isfile(f):
            os.unlink(f)
    log("%d mutants of %d files; logs in %s" % (len(selected), len({m['file'] for m in selected}), work))

    appends_of, pns = setup(args.distro, selected)
    specs = {m["id"]: mutant_spec(m, appends_of, pns, args.distro) for m in selected}

    # Baseline: fingerprints of the unmutated metadata, and passing tests
    merged = {"local": sorted({r for s in specs.values() for r in s.get("local", [])}),
              "global": any(s.get("global") for s in specs.values()),
              "names": sorted({n for s in specs.values() for n in s.get("names", [])}),
              "config": sorted({v for s in specs.values() for v in s.get("config", [])})}
    start = time.monotonic()
    baseline = child_fingerprint(merged, os.path.join(work, "baseline.log"), os.path.join(work, "fp.json"))
    if baseline is None:
        sys.exit("can't parse the unmutated metadata; see %s/baseline.log" % work)
    if not args.no_baseline_tests:
        rc, results = child_tests(None, os.path.join(work, "baseline.log"), os.path.join(work, "results.json"), True)
        if rc or not results:
            sys.exit("the unmutated tests fail; fix that first (see %s/baseline.log)" % work)
        log("baseline: %d tests pass (%.1f min)" % (len(results), (time.monotonic() - start) / 60))

    rows = []
    try:
        for n, m in enumerate(selected, 1):
            start = time.monotonic()
            spec = specs[m["id"]]
            logfile = os.path.join(work, re.sub(r"[^\w.@~-]", "_", m["id"]) + ".log")
            path = os.path.join(ROOT, m["file"])
            with open(path) as f:
                text = f.read()
            with Restore(path, text):
                with open(path, "w") as f:
                    f.write(mutated_text(text, m))
                with open(logfile, "w") as f:
                    f.write("%s, lines %d-%d deleted:\n%s\n\n" % (m["file"], m["first"], m["last"], m["statement"]))
                failed = []
                fp = child_fingerprint(spec, logfile, os.path.join(work, "fp.json"))
                if fp is None:
                    outcome = "parse-error"
                elif fp == relevant(baseline, spec):
                    outcome = "equivalent"
                else:
                    differ = sorted(k for k, v in relevant(baseline, spec).items() if fp.get(k) != v)
                    with open(logfile, "a") as f:
                        f.write("differs from the unmutated parse in: %s\n" % ", ".join(differ))
                    scope = spec.get("local") if not spec.get("global") else None
                    rc, results = child_tests(scope, logfile, os.path.join(work, "results.json"), args.all_tests)
                    outcome, failed = classify(rc, results)
            if outcome == "survived":
                # Before calling it a survivor, make sure the unmutated
                # metadata still fingerprints as the baseline: in a long run,
                # something outside the files (bitbake's caches, the clock)
                # can make it drift, and then nothing would be equivalent
                fresh = child_fingerprint(spec, logfile, os.path.join(work, "fp.json"))
                if fresh is not None and fresh != relevant(baseline, spec):
                    with open(logfile, "a") as f:
                        f.write("the unmutated parse has drifted from the baseline; compared with it again\n")
                    baseline.update(fresh)
                    if fp == fresh:
                        outcome = "equivalent"
            row = {"id": m["id"], "file": m["file"], "line": m["first"], "kind": m["kind"],
                   "statement": m["statement"], "outcome": outcome, "failed": failed,
                   "verdict": verdict(outcome, triaged(triage, m), m["id"] in triage),
                   "seconds": round(time.monotonic() - start, 1)}
            rows.append(row)
            log("[%d/%d] %s:%d %s: %s%s%s" % (
                n, len(selected), m["file"], m["first"], m["kind"], outcome,
                " (%s)" % row["verdict"] if row["verdict"] else "",
                "; " + ", ".join(t.split(".")[-1] for t in failed) if failed else ""))
    finally:
        write_report(work, rows, triage)


def write_report(work, rows, triage):
    with open(os.path.join(work, "report.json"), "w") as f:
        json.dump(rows, f, indent=1)
    counts = {}
    by_kind = {}
    for r in rows:
        counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
        k = by_kind.setdefault(r["kind"], {})
        k[r["outcome"]] = k.get(r["outcome"], 0) + 1
    caught = sum(r["outcome"] in KILLED for r in rows)
    counted = caught + counts.get("survived", 0)
    outcomes = ["killed", "parse-error", "survived", "equivalent", "error"]
    lines = ["# Mutation testing report", ""]
    lines.append("Caught %d of %d mutants that changed the parsed metadata (%s)." % (
        caught, counted, ", ".join("%d %s" % (counts.get(o, 0), o) for o in outcomes)))
    lines += ["", "## By kind of statement", "", "| Kind | " + " | ".join(outcomes) + " |",
              "|---|" + "---|" * len(outcomes)]
    for k, c in sorted(by_kind.items(), key=lambda kv: -sum(kv[1].values())):
        lines.append("| %s | %s |" % (k, " | ".join(str(c.get(o, "")) for o in outcomes)))
    lines += ["", "## Survived", "", "| Mutant | Line | Statement | Verdict |", "|---|---|---|---|"]
    for r in rows:
        if r["outcome"] == "survived":
            why = (triaged(triage, r) or ("", ""))[1]
            lines.append("| `%s` | %d | `%s` | %s |" % (r["id"], r["line"], r["statement"].split("\n")[0][:70],
                                                       r["verdict"] + (": " + why if why else "")))
    lines += ["", "## Caught", "", "| Mutant | Line | Statement | Caught by |", "|---|---|---|---|"]
    for r in rows:
        if r["outcome"] in KILLED:
            lines.append("| `%s` | %d | `%s` | %s |" % (
                r["id"], r["line"], r["statement"].split("\n")[0][:70],
                "<br>".join(t.split(".")[-1] for t in r["failed"]) or r["outcome"]))
    with open(os.path.join(work, "report.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    log("\n" + lines[2] + "\nReport: %s" % os.path.join(work, "report.md"))


if __name__ == "__main__":
    main()
