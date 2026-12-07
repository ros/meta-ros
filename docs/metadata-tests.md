# Metadata tests

`tests/metadata/` holds tests of the metadata of a ROS distro layer. They
parse it the way bitbake does, through tinfoil, and check things that would
otherwise only fail in a build, often hours in, or only for whoever builds
that recipe. Nothing is fetched or built, so a run takes a minute or two.

The `metadata-tests` workflow runs them on every pull request and push that
touches `meta-ros-common`, `meta-ros2`, `meta-ros2-lyrical` or the tests.
Only meta-ros2-lyrical is tested so far.

## What they check

For the recipes in the distro layer, generated or not, and the recipes the
layer appends to (`tests/metadata/test_distro_layer.py`):

| Test | Fails when | Otherwise found by |
|---|---|---|
| `test_every_license_has_generic_text` | a name in `LICENSE` has no generic license text, e.g. superflore's `"BSD"` without the bbappend that corrects it, or is an obsolete name such as `"GPL-2"`; skipped recipes too | the `license-exists` QA error in `do_populate_lic`, the `obsolete-license` one in `do_package_qa` |
| `test_local_files_exist` | a `file://` entry in `SRC_URI` isn't on `FILESPATH`, e.g. a bbappend lacks its `FILESEXTRAPATHS` | `do_fetch` |
| `test_remote_files_have_checksums` | a downloaded `SRC_URI` entry has an unexpanded variable in it, or no checksum (e.g. a per-architecture variable that doesn't cover this machine) | `do_fetch` |
| `test_every_patch_is_used` | a patch in the layer isn't applied by any recipe, in any variant, skipped or not | `scripts/check-patch-files.sh`, run by hand |
| `test_patches_have_upstream_status` | a patch has no `Upstream-Status:` line | the `patch-status` QA check |
| `test_task_variables_expand` | a configure option, compiler flag or dependency refers to a variable that isn't set, left as a literal `${NAME}` | `do_configure`, or "Nothing PROVIDES" |
| `test_recipes_inherit_distro_class` | a recipe in the layer doesn't inherit `ros_distro_<distro>` | the wrong `ROS_DISTRO`, or a parse error |
| `test_meta_ros_recipes_resolve` | a meta-ros recipe that `bitbake world` builds has a dependency, direct or not, that nothing provides, and isn't skipped | `bitbake world`, yocto-check-layer's `test_world` |
| `test_buildtools_resolve` | a native recipe that `ROS_SUPERFLORE_GENERATED_BUILDTOOLS` makes of a distro recipe has a dependency nothing provides | the first build of a recipe that needs that tool |
| `test_supported_packages_are_buildable` | a package of `packagegroup-ros2-<distro>-supported` is skipped or can't be built (`ros_world_skip` drops it from the packagegroup silently) | nothing: the image just lacks it |
| `test_vendored_versions_are_selected` | a vendor package built against the system library (`gz-math-vendor`) doesn't get the version it vendors, for want of a `PREFERRED_VERSION` | `do_configure`, or at run time |
| `test_sdk_packages_are_available` | an entry of `ROS_SDK_TARGET_PACKAGES` or `ROS_SDK_HOST_PACKAGES` isn't provided, or a list is empty | `populate_sdk` |
| `test_dependencies_come_from_declared_layers` | a recipe depends on something only a layer outside the distro layer's `LAYERDEPENDS` (transitively) provides | a build without that layer; yocto-check-layer |
| `test_layer_version_matches_meta_ros`, `test_layer_series_matches_meta_ros` | `LAYERVERSION` or `LAYERSERIES_COMPAT` isn't meta-ros-common's, or the series isn't this oe-core's | a bitbake warning; yocto-check-layer |
| `test_baseline_platform_is_a_release_platform` | `ROS_DISTRO_BASELINE_PLATFORM` isn't one of the distro's release platforms in `ROS_DISTRO_RELEASE_PLATFORMS` | nothing |

`test_meta_ros_recipes_resolve` uses `resolve()` from
`scripts/generate-world-skips.py`, so it agrees with how the generated
`ros-distro-recipe-unavailable.inc` is made.

## Running them

In a bitbake build directory whose `bblayers.conf` has oe-core, meta-oe,
meta-python, meta-multimedia, meta-networking, meta-ros-common, meta-ros2 and
one ROS distro layer:

```bash
source openembedded-core/oe-init-build-env build
/path/to/meta-ros/tests/metadata/run                       # all of them
/path/to/meta-ros/tests/metadata/run -k license            # names matching "license"
/path/to/meta-ros/tests/metadata/run test_distro_layer.Sdk
```

`.github/workflows/metadata-tests.yml` shows the whole setup. The first run
parses every recipe (about 20 seconds on 32 cores, a few minutes on a
4-core CI runner); later runs reuse bitbake's parse cache.

## Known issues

Problems that already existed when a test was written are listed in
`tests/metadata/known-issues/<distro>.txt`, one `<test method> <key>` line
each, with a comment saying why. The test passes despite them, so it still
catches every new problem. Once a listed problem is fixed, the test fails
until its line is removed, so the list only shrinks.

To list the keys of a test's current problems:

```bash
ROS_METADATA_TEST_PRINT_KEYS=1 tests/metadata/run -k patch_is_used
```

Don't add a line for a problem your change introduces: fix the problem.

## Writing a test

- Put a test of every distro layer in `test_distro_layer.py`, and one of a
  single distro in `test_<distro>.py`, skipped for other distros.
- Use `rosmeta`: `rosmeta.distro_recipes()`, `rosmeta.parse(fn)` (cached),
  `rosmeta.recipecache()` for what bitbake's parse cache holds. Iterating
  over `distro_recipes()` honours `ROS_METADATA_TEST_SCOPE`, which
  `scripts/mutate-metadata.py` sets to test only what a mutant affects.
- Collect every problem and report them together through `self.check()`,
  keyed by something that survives a regeneration (a recipe name rather than
  its versioned file name), so that known issues can be listed.
- Check a property a build depends on, not a restatement of the metadata:
  "every LICENSE has a license text" catches hundreds of possible mistakes,
  "rclcpp's LICENSE is Apache-2.0" catches one, and breaks on the next
  regeneration.

[docs/mutation-testing.md](mutation-testing.md) describes how to find out
what the tests miss.
