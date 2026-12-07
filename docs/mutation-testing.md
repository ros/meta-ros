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
   `ros2-image-sdktest`) and any recipe the statement names. If the
   fingerprint matches the unmutated one, the mutant is **equivalent**: the
   statement changes nothing in this configuration, and there's nothing to
   test.
3. Otherwise run the tests. For a bbappend or recipe, the per-recipe tests
   check only the recipes it affects (`ROS_METADATA_TEST_SCOPE`).
4. Restore the file.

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
scripts/mutate-metadata.py --kind LICENSE --sample 20 # 20 random LICENSE mutants
scripts/mutate-metadata.py --files 'meta-ros2-lyrical/recipes-bbappends/rclcpp/*'
scripts/mutate-metadata.py --only <id> ...            # rerun some mutants
scripts/mutate-metadata.py --untriaged                # skip mutants already triaged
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
  `do_configure` needs or a `-Wno-error` that `do_compile` needs. Record it
  in `tests/metadata/mutants/<distro>.txt` as `<id> gap # why`.

An equivalent mutant needs no test, but it may be a finding: a statement
that does nothing is usually a fix that upstream or a regeneration made
redundant, and can be deleted. Record one worth keeping (e.g. it only
matters for another `MACHINE`) as `<id> equivalent # why`.
