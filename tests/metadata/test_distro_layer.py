# SPDX-License-Identifier: MIT
"""Properties every recipe of the configured ROS distro layer must have.

Each test checks, from parsed metadata, something that would otherwise only
fail in a build: a QA error, a fetch error, "Nothing PROVIDES ...".
"Distro recipes" are the recipes in the distro layer, generated or not, and
the recipes elsewhere that the distro layer appends to.
"""
import glob
import importlib.util
import os
import re
import unittest

import rosmeta


def setUpModule():
    rosmeta.session()


class Licenses(rosmeta.MetadataTest, unittest.TestCase):

    slow = True  # parses every distro recipe

    def test_every_license_has_generic_text(self):
        """Every license name in LICENSE has a generic license text, or a
        SPDXLICENSEMAP entry leading to one, as oe-core's license-exists QA
        check (an error) requires in do_populate_lic. superflore copies
        package.xml's license, often a non-SPDX name such as "BSD" that a
        bbappend has to correct. Nor is it an obsolete name such as "GPL-2"
        (the obsolete-license QA check, an error in do_package_qa), though
        SPDXLICENSEMAP maps it to a text. Skipped recipes count too."""
        import oe.license
        config = rosmeta.config()
        known = set()
        for directory in [config.getVar("COMMON_LICENSE_DIR")] + (config.getVar("LICENSE_PATH") or "").split():
            if os.path.isdir(directory):
                known.update(os.listdir(directory))
        obsolete = set(oe.license.obsolete_license_list())
        problems = {}
        # Skipped recipes too: they build in a configuration with the
        # layers or features this one lacks
        for real, fns in rosmeta.distro_recipe_ids(include_skipped=True).items():
            d = rosmeta.parse(fns[0])
            pn, value = d.getVar("PN"), d.getVar("LICENSE") or ""
            try:
                names = oe.license.list_licenses(value)
            except oe.license.LicenseError as e:
                problems["%s:syntax" % pn] = "%s: LICENSE = %r doesn't parse: %s" % (rosmeta.short(real), value, e)
                continue
            for name in sorted(set(names) & obsolete):
                problems["%s:%s" % (pn, name)] = "%s: %r is an obsolete license name (LICENSE = %r)" % (
                    rosmeta.short(real), name, value)
            for name in sorted(n.replace("+", "").replace("*", "") for n in names):
                if (name in known or name == "CLOSED" or d.getVarFlag("SPDXLICENSEMAP", name) in known
                        or d.getVarFlag("NO_GENERIC_LICENSE", name)):
                    continue
                problems["%s:%s" % (pn, name)] = "%s: no generic license text for %r (LICENSE = %r)" % (
                    rosmeta.short(real), name, value)
        self.check(problems, "license problem")


def local_urls(d):
    """{file:// url: the path the fetcher resolves it to} in SRC_URI."""
    import bb.fetch2
    urls = {}
    for url in (d.getVar("SRC_URI") or "").split():
        if url.startswith("file://"):
            urls[url] = os.path.realpath(bb.fetch2.Fetch([url], d).localpath(url))
    return urls


class Sources(rosmeta.MetadataTest, unittest.TestCase):

    slow = True  # parses every distro recipe

    def test_local_files_exist(self):
        """Every file:// entry in SRC_URI is found on FILESPATH, including in
        recipes skipped here (e.g. for want of meta-qt6 or x11) that others
        build. bitbake reports a missing file while parsing, but only for
        recipes it doesn't skip. A bbappend that adds a patch also has to
        extend FILESEXTRAPATHS to the directory the patch is in."""
        problems = {}
        for real, fns in rosmeta.distro_recipe_ids(include_skipped=True).items():
            for fn in fns:
                d = rosmeta.parse(fn)
                for url, path in local_urls(d).items():
                    if not os.path.exists(path):
                        problems["%s:%s" % (d.getVar("PN"), url)] = "%s (%s): %s isn't on FILESPATH" % (
                            rosmeta.short(real), d.getVar("PN"), url)
        self.check(problems, "missing file")

    @staticmethod
    def _patch_dirs(real):
        """The directories of the distro layer's bbappends (or recipe) for a
        recipe, which is where its local files are."""
        layer = rosmeta.distro_layer()
        return {os.path.dirname(os.path.realpath(f))
                for f in [real] + rosmeta.appends(real) if rosmeta.in_dir(f, layer)}

    def test_every_patch_is_used(self):
        """Every patch in the distro layer is applied by some recipe, skipped
        or not: its SRC_URI resolves to it through FILESPATH. An unused patch
        is usually left behind when its bbappend stopped adding it, e.g.
        when the recipe was regenerated."""
        recipes = rosmeta.distro_recipe_ids(in_scope=False, include_skipped=True)
        dirs = {real: self._patch_dirs(real) for real in recipes}
        limit = rosmeta.scope()
        checked_dirs = set().union(*[dirs[r] for r in recipes if limit is None or r in limit])
        used = set()
        for real, fns in recipes.items():
            # Only recipes sharing a directory with the checked patches can use them
            if dirs[real] & checked_dirs:
                for fn in fns:
                    used.update(local_urls(rosmeta.parse(fn)).values())
        layer = rosmeta.distro_layer()
        if limit is None:
            # Everything, including directories no bbappend uses any more
            checked_dirs = glob.glob(os.path.join(layer, "recipes-*"))
        patches = set()
        for directory in checked_dirs:
            for ext in ("patch", "diff"):
                patches.update(os.path.realpath(p)
                               for p in glob.glob(os.path.join(directory, "**", "*." + ext), recursive=True))
        problems = {rosmeta.short(p): rosmeta.short(p) for p in patches - used if rosmeta.in_dir(p, layer)}
        self.check(problems, "patch(es) no recipe applies")

    def test_remote_files_have_checksums(self):
        """Every file a recipe of the distro layer downloads (an http, https
        or ftp entry in SRC_URI) has its URL fully expanded and a checksum
        (sha256sum, or one of the others bitbake accepts), or do_fetch fails
        ("No checksum specified"). A bbappend that builds
        the URL from per-architecture variables (microstrain-inertial-driver)
        must cover this machine's. Skipped recipes count too."""
        import bb.fetch2
        problems = {}
        for real, fns in rosmeta.distro_recipe_ids(include_skipped=True).items():
            d = rosmeta.parse(fns[0])
            pn = d.getVar("PN")
            for url in (d.getVar("SRC_URI") or "").split():
                if not url.startswith(("http://", "https://", "ftp://")):
                    continue
                if "${" in url:
                    problems["%s:%s" % (pn, url)] = "%s: SRC_URI has an unexpanded %s" % (pn, url)
                    continue
                name = bb.fetch2.decodeurl(url)[5].get("name")
                prefix = name + "." if name else ""
                if not any(re.fullmatch(r"[0-9a-f]{32,128}", d.getVarFlag("SRC_URI", prefix + kind + "sum") or "")
                           for kind in ("md5", "sha1", "sha256", "sha384", "sha512")):
                    problems["%s:%s" % (pn, url)] = "%s: no checksum for %s (SRC_URI[%ssha256sum])" % (
                        pn, url, prefix)
        self.check(problems, "download(s) without a checksum")

    def test_patches_have_upstream_status(self):
        """Every patch in the distro layer has an Upstream-Status line, as
        oe-core's patch-status QA check requires."""
        problems = {}
        for path in glob.glob(os.path.join(rosmeta.distro_layer(), "recipes-*", "**", "*.patch"), recursive=True):
            with open(path, errors="replace") as f:
                if not re.search(r"^Upstream-Status: *\S", f.read(), re.MULTILINE):
                    problems[rosmeta.short(path)] = rosmeta.short(path)
        self.check(problems, "patch(es) without Upstream-Status")


class Classes(rosmeta.MetadataTest, unittest.TestCase):

    def test_recipes_inherit_distro_class(self):
        """Every recipe in the distro layer inherits ros_distro_<ROS_DISTRO>,
        which is what sets ROS_DISTRO for it (see that class). Skipped
        recipes too: a hand-written recipe that lost its require of the
        generated one (fuse-ros) is skipped here, but builds elsewhere."""
        inherits = rosmeta.recipecache().inherits
        layer = rosmeta.distro_layer()
        wanted = "ros_distro_%s.bbclass" % rosmeta.ros_distro()
        problems = {}
        for real, fns in rosmeta.distro_recipe_ids(include_skipped=True).items():
            if not rosmeta.in_dir(real, layer):
                continue
            fn = fns[0]
            if fn in inherits:
                classes = inherits[fn]
            else:  # skipped: not in the parse cache
                classes = rosmeta.parse(fn).getVar("__inherit_cache", False) or []
            if not any(c.endswith("/" + wanted) for c in classes):
                problems[rosmeta.short(real)] = "%s doesn't inherit %s" % (rosmeta.short(real), wanted)
        self.check(problems, "recipe(s) without the distro class")


def _world_skips_script():
    path = os.path.join(rosmeta.meta_ros_dir(), "scripts", "generate-world-skips.py")
    spec = importlib.util.spec_from_file_location("generate_world_skips", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def world_data():
    """The recipes that aren't skipped, as generate-world-skips.py's dump()
    records them for its resolve()."""
    rc = rosmeta.recipecache()
    by_fn = {}
    for attr in ("packages", "rproviders"):
        for name, fns in getattr(rc, attr).items():
            for fn in fns:
                by_fn.setdefault((attr, fn), set()).add(name)
    recipes = {}
    for fn, pn in rc.pkg_fn.items():
        rundeps = set()
        for deps in rc.rundeps[fn].values():
            rundeps.update(deps)
        recipes[fn] = {
            "pn": pn,
            "depends": sorted(set(rc.deps[fn])),
            "rundeps": sorted(rundeps),
            "provides": sorted(set(rc.fn_provides.get(fn, [])) | {pn}),
            "packages": sorted(by_fn.get(("packages", fn), ())),
            "rprovides": sorted(by_fn.get(("rproviders", fn), ())),
        }
    return {
        "recipes": recipes,
        "assume_provided": (rosmeta.getvar("ASSUME_PROVIDED") or "").split(),
        "dynamic": sorted(rc.packages_dynamic.keys()),
    }


def is_native(pn):
    return pn.endswith(("-native", "-nativesdk", "-cross", "-crosssdk")) or pn.startswith("nativesdk-")


class World(rosmeta.MetadataTest, unittest.TestCase):

    def test_meta_ros_recipes_resolve(self):
        """Every meta-ros target recipe that "bitbake world" builds (the
        version bitbake prefers, not skipped) has a provider for each build
        and runtime dependency, transitively; otherwise world, and with it
        yocto-check-layer's test_world, stops with "Nothing PROVIDES". A
        recipe that can't have one must be skipped, through
        ros-distro-recipe-blacklist.inc or the generated
        ros-distro-recipe-unavailable.inc (scripts/generate-world-skips.py)."""
        bad, recipes = _world_skips_script().resolve(world_data())
        meta_ros = rosmeta.meta_ros_dir()
        problems = {}
        for fn, causes in bad.items():
            pn = recipes[fn]["pn"]
            if fn.startswith("virtual:") or is_native(pn) or not rosmeta.in_dir(fn, meta_ros):
                continue
            preferred = rosmeta.session().find_best_provider(pn)[3]
            if preferred and os.path.realpath(preferred) != os.path.realpath(fn):
                continue  # world builds another version of it
            problems[pn] = "%s (%s): nothing provides %s" % (pn, rosmeta.short(fn), ", ".join(sorted(causes)))
        self.check(problems, "unbuildable recipe(s)")

    def test_buildtools_resolve(self):
        """Every native recipe of the distro layer that
        ROS_SUPERFLORE_GENERATED_BUILDTOOLS lists (ros_superflore_generated
        extends a recipe to native for it) and that isn't skipped has a
        provider for each dependency, transitively. Recipes depend on these
        through ROS_BUILDTOOL_DEPENDS; world only builds the ones they
        reach, so the test above doesn't see the rest. A native variant that
        can't be built is taken out with ROS_SUPERFLORE_GENERATED_BUILDTOOLS:remove
        in ros-distro.inc."""
        bad, recipes = _world_skips_script().resolve(world_data())
        layer = rosmeta.distro_layer()
        tools = set((rosmeta.getvar("ROS_SUPERFLORE_GENERATED_BUILDTOOLS") or "").split())
        problems = {}
        for fn, causes in bad.items():
            pn = recipes[fn]["pn"]
            if pn in tools and rosmeta.in_dir(fn, layer):
                problems[pn] = "%s (%s): nothing provides %s" % (pn, rosmeta.short(fn), ", ".join(sorted(causes)))
        self.check(problems, "unbuildable build tool(s)")


class Expansion(rosmeta.MetadataTest, unittest.TestCase):

    slow = True  # parses every distro recipe

    # What the build tasks pass on: configure options, flags, dependencies
    TASK_VARS = ("EXTRA_OECMAKE", "EXTRA_OECONF", "EXTRA_OEMAKE", "PACKAGECONFIG_CONFARGS",
                 "CFLAGS", "CXXFLAGS", "LDFLAGS", "DEPENDS", "RDEPENDS:${PN}", "RRECOMMENDS:${PN}")

    def test_task_variables_expand(self):
        """No variable the build tasks use (configure options, compiler
        flags, dependencies) of a distro recipe refers to a variable that
        isn't set, which bitbake leaves as a literal ${NAME}: CMake gets
        -DARCHITECTURE=${RC_GENICAM_API_ARCHITECTURE}, or a dependency
        nothing provides. A bbappend that sets the variable only for some
        architectures must cover this machine's. Skipped recipes count too."""
        problems = {}
        for real, fns in rosmeta.distro_recipe_ids(include_skipped=True).items():
            d = rosmeta.parse(fns[0])
            pn = d.getVar("PN")
            for var in self.TASK_VARS:
                var = d.expand(var)
                for ref in sorted(set(re.findall(r"\$\{[^}]*\}", d.getVar(var) or ""))):
                    problems["%s:%s:%s" % (pn, var.replace(":" + pn, ""), ref)] = (
                        "%s: %s refers to %s, which isn't set (%s)" % (pn, var, ref, rosmeta.short(real)))
        self.check(problems, "unexpanded reference(s)")


class LayerDepends(rosmeta.MetadataTest, unittest.TestCase):

    def test_dependencies_come_from_declared_layers(self):
        """Every build and runtime dependency of a recipe in the distro layer
        has a provider in the layer itself or in a layer it declares in
        LAYERDEPENDS, directly or through those layers' own LAYERDEPENDS.
        Otherwise a user with only the declared layers gets "Nothing
        PROVIDES", and yocto-check-layer can't add the missing layer."""
        config = rosmeta.config()
        collections = (config.getVar("BBFILE_COLLECTIONS") or "").split()
        patterns = {c: re.compile(config.getVar("BBFILE_PATTERN_" + c) or "^$") for c in collections}

        def layer_of(fn):
            real = rosmeta.realfn(fn)
            matches = [c for c, p in patterns.items() if p.match(real)]
            return max(matches, key=lambda c: len(patterns[c].pattern)) if matches else None

        def depends(c):
            words = (config.getVar("LAYERDEPENDS_" + c) or "").split()
            return [w for w in words if not w.startswith("(") and not w.endswith(")")]

        layer = layer_of(next(iter(rosmeta.distro_recipes(in_scope=False).values())))
        allowed, todo = set(), [layer]
        while todo:
            c = todo.pop()
            if c not in allowed:
                allowed.add(c)
                todo.extend(depends(c))
        data = world_data()
        assume = set(data["assume_provided"])
        providers, rproviders = {}, {}
        for fn, r in data["recipes"].items():
            for p in r["provides"]:
                providers.setdefault(p, set()).add(layer_of(fn))
            for p in r["packages"] + r["rprovides"]:
                rproviders.setdefault(p, set()).add(layer_of(fn))
        problems = {}
        for fn, r in data["recipes"].items():
            if layer_of(fn) != layer:
                continue
            for dep, table in [(d, providers) for d in r["depends"]] + [(d, rproviders) for d in r["rundeps"]]:
                if dep in assume or dep not in table or table[dep] & allowed:
                    continue  # unprovided dependencies are test_meta_ros_recipes_resolve's
                problems["%s:%s" % (r["pn"], dep)] = "%s depends on %s, provided only by %s" % (
                    r["pn"], dep, ", ".join(sorted(str(c) for c in table[dep])))
        self.check(problems, "dependencies on undeclared layers")


class LayerConf(rosmeta.MetadataTest, unittest.TestCase):

    def _collection(self):
        config = rosmeta.config()
        layer = rosmeta.distro_layer()
        own = [c for c in (config.getVar("BBFILE_COLLECTIONS") or "").split()
               if (config.getVar("BBFILE_PATTERN_" + c) or "").lstrip("^").rstrip("/") == layer]
        self.assertEqual(len(own), 1, "no collection for %s" % layer)
        return own[0]

    def test_layer_version_matches_meta_ros(self):
        """The distro layer has the same LAYERVERSION as meta-ros-common: all
        meta-ros sub-layers share one, which says how their recipes are
        organized (see the history comment in each conf/layer.conf), and
        which other layers' LAYERDEPENDS can require."""
        config = rosmeta.config()
        own = self._collection()
        expected = config.getVar("LAYERVERSION_ros-common-layer")
        actual = config.getVar("LAYERVERSION_" + own)
        problems = {}
        if actual != expected:
            problems[own] = "LAYERVERSION_%s is %r, but meta-ros-common's is %r" % (own, actual, expected)
        self.check(problems, "layer version problem")

    def test_baseline_platform_is_a_release_platform(self):
        """ROS_DISTRO_BASELINE_PLATFORM (ros-distro.inc; ros_distro.bbclass
        adds it to DISTROOVERRIDES) is one of the platforms the ROS distro
        is released for, as superflore records them in
        ROS_DISTRO_RELEASE_PLATFORMS. It goes stale when a distro moves to a
        new Ubuntu release."""
        platform = rosmeta.getvar("ROS_DISTRO_BASELINE_PLATFORM")
        platforms = (rosmeta.getvar("ROS_DISTRO_RELEASE_PLATFORMS") or "").split()
        problems = {}
        if platform not in platforms:
            problems["ROS_DISTRO_BASELINE_PLATFORM"] = (
                "ROS_DISTRO_BASELINE_PLATFORM is %r, not one of %s" % (platform, " ".join(platforms)))
        self.check(problems, "baseline platform problem")

    def test_layer_series_matches_meta_ros(self):
        """The distro layer's LAYERSERIES_COMPAT is meta-ros-common's, and
        names a release this oe-core is: each branch of meta-ros declares its
        own Yocto release only (see AGENTS.md). Without it, bitbake only
        warns, and yocto-check-layer fails."""
        config = rosmeta.config()
        own = self._collection()
        actual = (config.getVar("LAYERSERIES_COMPAT_" + own) or "").split()
        expected = (config.getVar("LAYERSERIES_COMPAT_ros-common-layer") or "").split()
        core = (config.getVar("LAYERSERIES_CORENAMES") or "").split()
        problems = {}
        if actual != expected:
            problems[own] = "LAYERSERIES_COMPAT_%s is %r, but meta-ros-common's is %r" % (own, actual, expected)
        elif not set(actual) & set(core):
            problems[own] = "LAYERSERIES_COMPAT_%s is %r, but oe-core is %r" % (own, actual, core)
        self.check(problems, "layer series problem")


class Vendored(rosmeta.MetadataTest, unittest.TestCase):

    slow = True  # parses every distro recipe

    def test_vendored_versions_are_selected(self):
        """A vendor package built against the system's library (DESCRIPTION
        "Vendor package for: <name> <version>", e.g. gz-math-vendor) gets the
        version of <name> it vendors: the one bitbake selects for <name>,
        through PREFERRED_VERSION_<name> in ros-distro-preferred-versions.inc
        when several are available."""
        tinfoil = rosmeta.session()
        pns = set(rosmeta.recipe_ids().values())
        problems = {}
        for real, fn in rosmeta.distro_recipes().items():
            d = rosmeta.parse(fn)
            m = re.match(r"Vendor package for: (\S+) (\d[\w.]*)", d.getVar("DESCRIPTION") or "")
            if not m or m.group(1) not in pns:
                continue  # vendors something this layer doesn't build from a recipe
            name, version = m.groups()
            if name not in (d.getVar("DEPENDS") or "").split():
                continue  # builds its own copy
            best = tinfoil.find_best_provider(name)[3]
            selected = rosmeta.recipecache().pkg_pepvpr[best][1] if best else None
            if selected != version:
                problems["%s:%s" % (d.getVar("PN"), name)] = "%s vendors %s %s, but bitbake selects %s %s" % (
                    d.getVar("PN"), name, version, name, selected)
        self.check(problems, "vendored version(s) not selected")


class Supported(rosmeta.MetadataTest, unittest.TestCase):

    def test_supported_packages_are_buildable(self):
        """Every package of packagegroup-ros2-<distro>-supported ("the
        packages tested for each Patch Release") is neither skipped nor
        unbuildable, so none silently drops out: ros_world_skip removes a
        skipped package from the packagegroup without a word. A package
        that this configuration can't build (it needs an optional layer, a
        DISTRO_FEATURE or a license flag) is a known issue."""
        group = "packagegroup-ros2-%s-supported" % rosmeta.ros_distro()
        pns = set(rosmeta.recipe_ids().values())
        if group not in pns:
            self.skipTest("no %s" % group)
        # The RDEPENDS as written: once parsed, ros_world_skip has already
        # dropped the skipped ones
        fn = next(f for f, p in rosmeta.recipe_ids().items() if p == group)
        with open(rosmeta.realfn(fn)) as f:
            text = f.read()
        m = re.search(r'^RDEPENDS:\$\{PN\}\s*=\s*"((?:[^"\\]|\\\n|\\.)*)"', text, re.MULTILINE)
        self.assertTrue(m, "no RDEPENDS:${PN} = \"...\" in %s" % rosmeta.short(rosmeta.realfn(fn)))
        wanted = m.group(1).replace("\\\n", " ").split()
        bad, recipes = _world_skips_script().resolve(world_data())
        bad_pns = {recipes[fn]["pn"]: causes for fn, causes in bad.items()}
        problems = {}
        for pn in wanted:
            reason = rosmeta.config().getVarFlag("SKIP_RECIPE", pn)
            if reason:
                problems[pn] = "%s is skipped: %s" % (pn, reason[:200])
            elif pn not in pns:
                problems[pn] = "%s: no such recipe, or it is skipped" % pn
            elif pn in bad_pns:
                problems[pn] = "%s: nothing provides %s" % (pn, ", ".join(sorted(bad_pns[pn])))
        self.check(problems, "supported package(s) that can't be built")


class Sdk(rosmeta.MetadataTest, unittest.TestCase):

    def _available(self):
        rc = rosmeta.recipecache()
        return set(rc.packages) | set(rc.rproviders)

    def test_sdk_packages_are_available(self):
        """Every package in ROS_SDK_TARGET_PACKAGES and ROS_SDK_HOST_PACKAGES
        (ros-sdk.inc; ros2-image-sdktest and packagegroup-ros2-dev install
        them) is provided by a recipe that isn't skipped; otherwise
        populate_sdk fails. Neither list is empty: an SDK without them has
        no ROS in it."""
        available = self._available()
        problems = {}
        for var in ("ROS_SDK_TARGET_PACKAGES", "ROS_SDK_HOST_PACKAGES"):
            pkgs = (rosmeta.getvar(var) or "").split()
            if not pkgs:
                problems[var] = "%s is empty" % var
            for pkg in pkgs:
                if pkg not in available:
                    problems["%s:%s" % (var, pkg)] = "%s: nothing provides %s" % (var, pkg)
        self.check(problems, "unavailable SDK package(s)")


if __name__ == "__main__":
    unittest.main()
