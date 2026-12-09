# Mutation testing of meta-ros2-lyrical

Passing tests show the metadata works. They don't show the tests would
notice if it broke. Mutation testing checks that: it makes a small,
deliberate break (a *mutant*) and runs the tests. If a test fails, the
mutant is **killed**. If every test passes, it **survived**, and that is a
concrete example of a change nobody would notice until a build, or a user,
did.

[`docs/metadata-tests.md`](metadata-tests.md) describes the tests.

## Method

`scripts/mutate-metadata.py` generates the mutants from the hand-written
files of the distro layer: its bbappends, its hand-written recipes and
packagegroups, its class, `conf/layer.conf` and the
`conf/ros-distro/include/<distro>/*.inc` files. Generated files
(`generated-recipes/`, `include/<distro>/generated/`) aren't mutated: a fix
there is lost at the next regeneration anyway.

Each mutant deletes one statement: an assignment with its continuation
lines, an `inherit`, a `require`, or a whole function. Nearly every
hand-written line in meta-ros exists to fix a generated recipe, so deleting
it is the regression that matters: the fix lost in a rename, a
regeneration or a bad merge.

For each mutant, one at a time:

1. Delete the statement, in place.
2. Parse the result and fingerprint what it can affect: every variable of
   every variant of the recipes a bbappend or recipe applies to; for a
   class or conf file, every recipe's dependencies, packages, inherits,
   version and skip reason, plus a few probe recipes (the packagegroups and
   `ros2-image-sdktest`) and any recipe the statement names; for
   `conf/layer.conf`, which only the cooker reads, the variable itself. If
   the fingerprint matches the unmutated one, the mutant is **equivalent**:
   the statement changes nothing in this configuration, and there's
   nothing to test.
3. Otherwise run the tests, cheapest first, stopping at the first failure.
   For a bbappend or recipe, the per-recipe tests check only the recipes it
   affects (`ROS_METADATA_TEST_SCOPE`).
4. Restore the file.

Two parses of the same metadata differ unless the comparison is careful:
the clock (`DATETIME`), the process (`PID`, log file names) and the order of
Python sets all reach the datastore. The fingerprint pins the first two
before comparing, and compares values and skip reasons as sorted words. A
probe recipe counts only variables it changes from the configuration's, so
that a conf mutant isn't "different" merely because every recipe carries a
copy of the configuration; a recipe value that the configuration's
expression gives anyway (a class setting `ROS_DISTRO = "lyrical"`) counts as
unchanged.

If bitbake can't parse the mutated metadata, the mutant is a
**parse-error**: caught, though by bitbake rather than by a test.

The unmutated tests run first and must pass, or a failure under a mutant
means nothing.

A local mutant takes 10 to 15 seconds; a conf or class mutant, which
invalidates bitbake's parse cache, takes a minute or two.

## Running it

In a build directory set up as for the metadata tests, with the files to be
mutated committed (they are edited in place, and restored afterwards):

```bash
scripts/mutate-metadata.py --list                     # every mutant, with its id and kind
scripts/mutate-metadata.py --per-kind 4               # up to 4 random mutants of each kind
scripts/mutate-metadata.py --kind LICENSE --sample 20 # 20 random LICENSE mutants
scripts/mutate-metadata.py --files 'meta-ros2-lyrical/recipes-bbappends/rclcpp/*'
scripts/mutate-metadata.py --only <id> ...            # rerun some mutants
scripts/mutate-metadata.py --untriaged                # skip mutants (and kinds) already triaged
scripts/mutate-metadata.py --all-tests                # every test on each mutant, not only to the first failure
```

Logs, `report.md` and `report.json` go to `$BUILDDIR/mutate/<distro>/`. If
a run is interrupted hard enough that a file isn't restored, `git checkout
-- <file>` restores it.

## Triage

A survived mutant is one of:

- **A missing test.** Write a test that fails with the mutant and passes
  without it, then rerun the mutant with `--only`. Prefer a test of a
  property that the statement is one instance of, so that one test kills a
  whole kind of mutant, and catches the next recipe regenerated without its
  fix.
- **A known gap**: something only a build shows, such as a `DEPENDS` that
  `do_configure` needs or a `-Wno-error` that `do_compile` needs, or what
  only another configuration shows (another `MACHINE`, a layer this one
  lacks). Record it in `tests/metadata/mutants/<distro>.txt` as
  `<id> gap # why`, or for every mutant of a kind as `kind:<kind> gap # why`.
  A kind's line only applies to survivors: a mutant of that kind that a
  test kills is still reported killed.

A survivor can be equivalent too, though the parse changed: deleting a
`DESCRIPTION` or a variable no class reads. Record it as `equivalent`.

An equivalent mutant needs no test, but it may be a finding: a statement
that does nothing is usually a fix that upstream or a regeneration made
redundant, and can be deleted. Record one worth keeping (e.g. it only
matters for another `MACHINE`) as `<id> equivalent # why`.

## Results for meta-ros2-lyrical

The layer has 2527 mutants. They were sampled by kind (`--per-kind`), so
that a few thousand `LICENSE` and `SKIP_RECIPE` lines didn't crowd out the
rarer kinds, over three rounds after a trial; each survivor led to a test or to a line in
`tests/metadata/mutants/lyrical.txt`, and the next round sampled only what
was left untriaged.

| Round | Sample | Changed the parse | Caught (killed + parse error) | Survived | Equivalent |
|---|---|---|---|---|---|
| 2 | `--per-kind 4`, all kinds | 91 | 29 (23 + 6) | 62 | 19 |
| 3 | `--per-kind 4 --untriaged` | 68 | 37 (31 + 6) | 31 | 17 |
| 4 | `--per-kind 12 --untriaged`, mostly `LICENSE`, `SKIP_RECIPE`, `SRC_URI`, `FILESEXTRAPATHS`, `ROS_UNRESOLVED_DEP` | 73 | 69 (54 + 15) | 4 | 30 |

(Round 1 was a 7-mutant trial of the runner.) The tests were written
between rounds, so each round ran against more of them: when round 3's 31
survivors were run again with the round's tests, one was killed, four were
equivalent (the baseline had drifted during round 3, which the runner now
rechecks) and the other 26 were triaged. Round 4's four survivors led to
one more test and three triage lines. The parse-error mutants count as
caught: bitbake itself rejects the metadata.

### Tests the survivors led to

| Survivor | Test |
|---|---|
| `LAYERDEPENDS`, `BBFILE_COLLECTIONS` deleted from `layer.conf` | `test_dependencies_come_from_declared_layers` |
| `LAYERVERSION`, `LAYERSERIES_COMPAT` deleted (bitbake only warns) | `test_layer_version_matches_meta_ros`, `test_layer_series_matches_meta_ros` |
| the `require` of `ros-sdk.inc`, `ROS_SDK_*_PACKAGES` deleted | `test_sdk_packages_are_available` fails on an empty list too |
| `ROS_SUPERFLORE_GENERATED_BUILDTOOLS:remove` of an unbuildable native tool deleted | `test_buildtools_resolve` |
| `ROS_DISTRO_BASELINE_PLATFORM` deleted | `test_baseline_platform_is_a_release_platform` |
| a `LICENSE` fix deleted from the bbappend of a recipe skipped here (tile-map, rqt-topic, ur-description) | `test_every_license_has_generic_text` checks skipped recipes too |
| `MSCL_ARCH`, `MSCL_CHECKSUM`, `MSCL_VERSION` (this machine's) deleted from microstrain-inertial-driver | `test_remote_files_have_checksums` |
| `RC_PROJECT_VERSION`, this machine's `RC_GENICAM_API_ARCHITECTURE` deleted from rc-genicam-api | `test_task_variables_expand` |
| the `require` of the generated recipe deleted from fuse-ros (skipped here) | `test_recipes_inherit_distro_class` checks skipped recipes too |
| an obsolete license name (`GPL-2`) restored by deleting video-to-image-msg-publisher's `LICENSE` fix | `test_every_license_has_generic_text` flags obsolete names too |
| a `PREFERRED_VERSION` of a vendored library (gz-math, sdformat, ...) | `test_vendored_versions_are_selected`; every such pin is the newest version available now, so deleting one is equivalent until a newer one is added |

Three more things came out of writing them, recorded as known issues:
native build tools nothing can build (`ament-nodl-native`,
`gz-common-vendor-native`, `rmf-building-map-tools-native`), and recipes
skipped here whose `LICENSE` has no license text (spacenav `BSD`, wiimote
`GPL`, rqt-dotgraph `CC0`).

### What the tests can't catch

What survives is triaged by kind, mostly:

- **Only a build shows it**: compiler and linker flags, CMake options,
  `ROS_BUILDTOOL_DEPENDS` and `ROS_BUILD_DEPENDS` additions, `inherit`s
  (`pkgconfig`, `ros_insane_dev_so`, ...), `do_install` functions, `FILES`,
  `INSANE_SKIP`, `SRCREV`, `LIC_FILES_CHKSUM`, `ROS_BUILD_TYPE`, a runtime
  dependency the package needs to run (`RDEPENDS += "bash"`). Nothing in
  the metadata says which are needed: the sources do.
- **Only another configuration shows it**: lines for another `MACHINE`
  (`COMPATIBLE_MACHINE`, per-architecture variables), the `webos`
  override, and everything about recipes this configuration skips because
  a layer is missing (meta-qt6, meta-zenoh, meta-python-ai...): the CI
  configuration has only the hard `LAYERDEPENDS`, so 391 of the layer's
  1807 recipes are skipped in it, and a mutant of their bbappends can only be caught by
  the tests that read skipped recipes too. A second CI configuration with
  the optional layers would cover them.
- **Documentation**: `DESCRIPTION`, `SUMMARY`, `HOMEPAGE`
  (`equivalent`).

### Findings

Statements that change nothing, or that look wrong, found along the way:

- `PYPI_PACKAGE` in `python3-rosdoc2_0.2.1.bb` is unused: the recipe
  fetches from git and doesn't inherit `pypi`.
- `ROS_UNRESOLVED_DEP-opende = ""` in ompl's bbappend is unused: the
  generated ompl no longer depends on opende.
- `NOT_INCLUDED` in fields2cover's bbappend names three patches that no
  longer exist.
- The `octomap` `BBMASK` matches nothing: lyrical has no generated octomap.
  The `librealsense2` `BBMASK` gives no reason, and the generated recipe
  resolves here without it.
- `packagegroup-ros-world-lyrical.bb` removes `yasmin-viewer` (and
  `yasmin-demos`) because they "depend on python3-expiringdict": they no
  longer do, and meta-ros-common provides it anyway.
- `SKIP_RECIPE[nav2-system-tests]` gives "depends on nav2-bringup", but
  nav2-bringup is only in its `ROS_TEST_DEPENDS`: probably stale.
- The `gripper` skip group drops packages no recipe needs (nothing depends
  on `gripper-controllers`); `libqglviewer` skips only octovis, which `qt6`
  skips too.
- `meta-ros2/recipes-support/pid-controller/pid-controller_1.0.bb` (RPS98's
  `pid_controller`) has the same name as ros2_controllers' generated
  `pid-controller`, which bitbake selects; nothing uses the first.
- Of the 24 `PREFERRED_VERSION`s in `ros-distro-preferred-versions.inc`,
  only pcl's and graphviz's change what bitbake selects here; the others
  name the newest version available, or a recipe skipped here (the gz
  recipes, dartsim).
- meta-ros2-rolling's `ROS_DISTRO_BASELINE_PLATFORM` is still
  `ubuntu-focal`.

### The runner

Most of the work of the first rounds went into the comparison, not the
tests: until two parses of the same metadata compared equal, every mutant
looked like a change (see [Method](#method)). In a long run the baseline
can still drift from the unmutated metadata, so a survivor is compared
again with a fresh fingerprint before it is reported.

## References

The method follows the mutation-testing literature:

- R. A. DeMillo, R. J. Lipton and F. G. Sayward, "Hints on Test Data
  Selection: Help for the Practicing Programmer", *IEEE Computer* 11(4),
  pp. 34–41, 1978. Mutation testing: plant small faults and see whether
  the tests notice.
- Y. Jia and M. Harman, "An Analysis and Survey of the Development of
  Mutation Testing", *IEEE Transactions on Software Engineering* 37(5),
  2011. The standard survey.
  <https://mutationtesting.uni.lu/survey.pdf>
- L. Deng, J. Offutt and N. Li, "Empirical Evaluation of the Statement
  Deletion Mutation Operator", ICST 2013, pp. 84–93. Deleting statements
  alone gives tests nearly as good as larger sets of mutation operators,
  with far fewer mutants and few equivalent ones: the only mutation this
  script makes.
- M. Papadakis, Y. Jia, M. Harman and Y. Le Traon, "Trivial Compiler
  Equivalence: A Large Scale Empirical Study of a Simple, Fast and
  Effective Equivalent Mutant Detection Technique", ICSE 2015,
  pp. 936–946. A mutant whose compiled program equals the original's is
  equivalent; here the parsed datastores are compared instead.
  <https://orbilu.uni.lu/bitstream/10993/20289/1/ICSE15.pdf>
- L. Zhang, S.-S. Hou, J.-J. Hu, T. Xie and H. Mei, "Is Operator-Based
  Mutant Selection Superior to Random Mutant Selection?", ICSE 2010.
  Random sampling (`--per-kind`) does as well as choosing operators.
- G. Petrović and M. Ivanković, "State of Mutation Testing at Google",
  ICSE-SEIP 2018, pp. 163–171. Mutation testing in practice: surface only
  the survivors someone can act on, and record why the rest don't matter.
  <https://research.google/pubs/state-of-mutation-testing-at-google/>

In the OpenEmbedded community,
[meta-shift](https://github.com/shift-left-test/meta-shift) runs mutation
testing (`do_checktest`) on the C/C++ source that recipes build, to judge
that software's unit tests. This script mutates the metadata instead, to
judge `tests/metadata`; the checks it complements are
`yocto-check-layer`, patchtest, oe-selftest and the build-time QA checks
of `insane.bbclass`.
