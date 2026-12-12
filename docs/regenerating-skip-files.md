# Regenerating the skip files after a recipe sync

After a ROS distro's recipes are synced (`scripts/ros-generate-recipes.sh`, or cherry-picked from a sync
pull request), `meta-ros2-<distro>/conf/ros-distro/include/<distro>/generated/ros-distro-recipe-unavailable.inc`
is stale, or missing, and `bitbake` can fail to parse. This page describes how to regenerate it and how to
check `packagegroup-ros-world-<distro>.bb`. It applies to any distro and Yocto release; replace `<distro>`
(for example `lyrical`, `kilted`, `jazzy`). See `docs/scripts.md` for how the two skip-generation scripts differ.

`scripts/ros-regenerate-skip-files.sh` runs steps 2 to 5 and the checks of step 6 for you:

```sh
scripts/ros-regenerate-skip-files.sh -d <distro> -c <oe-core dir> -b <build dir> [-r] [-t seconds]
```

`-c` is the directory that holds `oe-init-build-env` (oe-core, or poky on releases that still have it).
`-b` is a configured build directory with every optional layer. `-r` removes orphaned bbappends. Run it with `-h`
for the other options. It restores the previous `.inc` if any step fails, and leaves the changes uncommitted.

## 1. Apply the sync

If the sync is a pull request, fetch it and cherry-pick its commits:

```sh
cd layers/meta-ros
git fetch origin pull/<number>/head:pr<number>
git log --oneline <branch>..pr<number>
git cherry-pick <oldest>^..<newest>
```

## 2. Remove orphaned bbappends

The sync can delete recipes without deleting their bbappends (the "Rename bbappends" commit only renames).
Bitbake then stops with:

```
ERROR: No recipes in default available for:
  .../recipes-bbappends/<name>/<name>_<version>.bbappend
```

`git rm` every bbappend listed and commit the removal. The script does this with `-r`; without it, the script stops
and lists them.

## 3. Dump the full and the minimal configurations

`generate-world-skips.py` compares two configurations, so it needs two dumps, both taken with an **empty** `.inc`:

* **full** - the normal build directory, with every optional layer (meta-qt6, meta-python-ai, meta-zenoh, ...).
* **minimal** - a build directory whose `bblayers.conf` has only the layers meta-ros requires (oe-core, meta-oe,
  meta-python, meta-multimedia, meta-networking, meta-perl, meta-poky and the meta-ros layers) and a `MACHINE`
  that needs no BSP layer (for example `qemuarm64`). The script builds it from the full `bblayers.conf`;
  `-k` changes which layers are kept and `-M` changes the machine.

For each build directory, with its `oe-init-build-env` sourced and bitbake's `lib` on `PYTHONPATH`:

```sh
: > meta-ros2-<distro>/conf/ros-distro/include/<distro>/generated/ros-distro-recipe-unavailable.inc
cd <oe-core dir>
source oe-init-build-env <build dir>
export PYTHONPATH=<bitbake dir>/lib
python3 <meta-ros>/scripts/generate-world-skips.py dump <full|min>.json
```

A dump parses every recipe, which takes a few minutes.

## 4. Generate the `.inc`

```sh
cd layers/meta-ros
python3 scripts/generate-world-skips.py generate min.json full.json \
  > meta-ros2-<distro>/conf/ros-distro/include/<distro>/generated/ros-distro-recipe-unavailable.inc
```

## 5. Check `packagegroup-ros-world-<distro>.bb`

`generate-skip-groups.py` and `update-skip-groups.py` maintain the `RDEPENDS:${PN}:remove` and
`ROS_SUPERFLORE_GENERATED_WORLD_PACKAGES_DEPENDING_ON_*` blocks from the "Missing or unbuildable dependency chain"
lines of a failed parse:

```sh
bitbake -n -k packagegroup-ros-world-<distro> > world.log 2>&1
python3 scripts/generate-skip-groups.py world.log > skip-groups.txt
python3 scripts/update-skip-groups.py meta-ros2-<distro>/recipes-core/packagegroups/packagegroup-ros-world-<distro>.bb skip-groups.txt
```

Be careful with the result:

* Against the **unmodified** packagegroup the log is empty, because its blocks already hide the failures, and
  `update-skip-groups.py` would delete every block as "resolved".
* With the blocks stripped, the generator names each group after the missing *recipe* (for example `qtx11extras`).
  Only the groups added with `ROS_WORLD_SKIP_GROUPS +=` in `ros-distro.inc` do anything, so blocks for any other
  name are inert.
* The first chain in the log can be the packagegroup itself; discard it.

Merge generator output only when it maps onto a group enabled in `ros-distro.inc`. If the existing blocks still
satisfy step 6, leave the packagegroup alone.

## 6. Verify

In both the full and the minimal build directory, this must print no `ERROR` and no
`Missing or unbuildable dependency chain` lines:

```sh
bitbake -n -k packagegroup-ros-world-<distro>
```

The dry run is slow because it lists every task. Once it has started running tasks, dependency resolution is
complete, and you can stop it. The script treats a timeout after that point as success.

`bitbake -n world` can still report errors that have nothing to do with ROS, such as a recipe from another layer that
needs a DISTRO_FEATURE the build does not enable. Do not add those to the packagegroup.

## 7. Commit

Commit the `.inc` (and the packagegroup, if it changed) separately from the sync commits, for example
`{<distro>} Regenerate ros-distro-recipe-unavailable.inc`. Regenerate the file after every recipe sync.
