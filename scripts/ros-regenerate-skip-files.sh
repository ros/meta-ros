#!/bin/bash
#
# Regenerate meta-ros2-<distro>/conf/ros-distro/include/<distro>/generated/ros-distro-recipe-unavailable.inc
# after a recipe sync, for any ROS 2 distro and Yocto release. See docs/regenerating-skip-files.md.
#
# Steps (each one is checked; the script stops at the first failure):
#   1. empty the .inc (the old one is kept and restored if anything fails)
#   2. parse the full build dir; list bbappends whose recipe no longer exists (--remove-orphans removes them)
#   3. dump the recipe data of the full build dir (every optional layer)
#   4. create a minimal build dir (only the layers meta-ros requires) and dump it
#   5. run "generate-world-skips.py generate" and write the .inc
#   6. verify: "bitbake -n -k packagegroup-ros-world-<distro>" in both build dirs reports no errors
#
# Usage: scripts/ros-regenerate-skip-files.sh -d DISTRO -c OE_CORE_DIR -b FULL_BUILD_DIR [options]
#
#   -d DISTRO     ROS distro, e.g. lyrical, kilted, jazzy
#   -c DIR        directory holding oe-init-build-env (oe-core, or poky on releases that still have it)
#   -b DIR        configured build directory with every optional layer (the "full" configuration)
#   -B DIR        bitbake directory (default: ../bitbake or bitbake next to -c, or $BITBAKEDIR)
#   -m DIR        where to create the minimal build dir (default: a temporary directory)
#   -k REGEX      layer paths kept in the minimal configuration (egrep, matched against BBLAYERS lines)
#   -M MACHINE    MACHINE for the minimal configuration (default: qemuarm64)
#   -t SECONDS    timeout for each verification run (default: 1800; 0 for none)
#   -r            remove (git rm and commit nothing) bbappends that have no recipe, instead of failing
#   -n            skip the verification step
#   -K            keep the temporary files and minimal build dir
#   -h            this help
#
# Run it from anywhere; it works on the meta-ros checkout that holds this script.

set -euo pipefail

SELF_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
META_ROS=$(cd "$SELF_DIR/.." && pwd)

DEFAULT_KEEP='openembedded-core/meta|poky/meta|meta-openembedded/meta-(oe|python|multimedia|networking|perl)|meta-yocto|meta-poky|/meta-ros/'

DISTRO= OE_CORE= FULL= BITBAKE_DIR= MIN= KEEP_RE=$DEFAULT_KEEP MIN_MACHINE=qemuarm64
TIMEOUT=1800 REMOVE_ORPHANS=0 VERIFY=1 KEEP_TMP=0

usage() { sed -n '2,/^set -e/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; }
die() { echo "ERROR: $*" >&2; exit 1; }
step() { echo; echo "==> $*"; }

while getopts "d:c:b:B:m:k:M:t:rnKh" opt; do
    case $opt in
        d) DISTRO=$OPTARG ;;
        c) OE_CORE=$OPTARG ;;
        b) FULL=$OPTARG ;;
        B) BITBAKE_DIR=$OPTARG ;;
        m) MIN=$OPTARG ;;
        k) KEEP_RE=$OPTARG ;;
        M) MIN_MACHINE=$OPTARG ;;
        t) TIMEOUT=$OPTARG ;;
        r) REMOVE_ORPHANS=1 ;;
        n) VERIFY=0 ;;
        K) KEEP_TMP=1 ;;
        h) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
done

[ -n "$DISTRO" ] || die "-d DISTRO is required (see -h)"
[ -n "$OE_CORE" ] || die "-c OE_CORE_DIR is required (see -h)"
[ -n "$FULL" ] || die "-b FULL_BUILD_DIR is required (see -h)"
[[ $TIMEOUT =~ ^[0-9]+$ ]] || die "-t needs a number of seconds"

OE_CORE=$(cd "$OE_CORE" && pwd) || die "no such directory: $OE_CORE"
[ -f "$OE_CORE/oe-init-build-env" ] || die "$OE_CORE has no oe-init-build-env"
FULL=$(cd "$FULL" && pwd) || die "no such directory: $FULL"
[ -f "$FULL/conf/bblayers.conf" ] || die "$FULL is not a configured build directory (no conf/bblayers.conf)"

if [ -z "$BITBAKE_DIR" ]; then
    for d in "${BITBAKEDIR:-}" "$OE_CORE/../bitbake" "$OE_CORE/bitbake"; do
        if [ -n "$d" ] && [ -d "$d/lib/bb" ]; then BITBAKE_DIR=$(cd "$d" && pwd); break; fi
    done
fi
[ -n "$BITBAKE_DIR" ] && [ -d "$BITBAKE_DIR/lib/bb" ] || die "cannot find bitbake; pass -B"

DISTRO_LAYER=$META_ROS/meta-ros2-$DISTRO
INC_REL=conf/ros-distro/include/$DISTRO/generated/ros-distro-recipe-unavailable.inc
INC=$DISTRO_LAYER/$INC_REL
PACKAGEGROUP=packagegroup-ros-world-$DISTRO
GENERATOR=$SELF_DIR/generate-world-skips.py
[ -d "$DISTRO_LAYER" ] || die "no layer $DISTRO_LAYER; is '$DISTRO' a valid distro?"
[ -f "$GENERATOR" ] || die "missing $GENERATOR"
[ -d "$DISTRO_LAYER/conf/ros-distro/include/$DISTRO/generated" ] || die "no generated/ directory for $DISTRO"

WORK=$(mktemp -d "${TMPDIR:-/tmp}/ros-skip-files.XXXXXX")
[ -n "$MIN" ] || MIN=$WORK/build-min
INC_BACKUP=$WORK/inc.orig
INC_EXISTED=0
if [ -f "$INC" ]; then INC_EXISTED=1; cp "$INC" "$INC_BACKUP"; fi
DONE=0

cleanup() {
    local rc=$?
    if [ $DONE -ne 1 ]; then
        if [ $INC_EXISTED -eq 1 ]; then cp "$INC_BACKUP" "$INC"; else rm -f "$INC"; fi
        echo "FAILED (exit $rc): restored the previous $INC_REL (or removed it, if there was none)" >&2
        echo "Logs are in $WORK" >&2
    elif [ $KEEP_TMP -eq 0 ]; then
        rm -rf "$WORK" 2>/dev/null || echo "Note: could not fully remove $WORK"
    else
        echo "Kept $WORK"
    fi
}
trap cleanup EXIT

# run_in_build DIR LOGFILE CMD...: run CMD inside the bitbake environment of build dir DIR.
run_in_build() {
    local dir=$1 log=$2
    shift 2
    (
        cd "$OE_CORE"
        # shellcheck disable=SC1091
        set +u; source ./oe-init-build-env "$dir" > /dev/null; set -u
        export PYTHONPATH=$BITBAKE_DIR/lib${PYTHONPATH:+:$PYTHONPATH}
        "$@"
    ) > "$log" 2>&1
}

# Same, with the verification timeout.
run_timed() {
    local dir=$1 log=$2
    shift 2
    if [ "$TIMEOUT" -gt 0 ]; then run_in_build "$dir" "$log" timeout "$TIMEOUT" "$@"
    else run_in_build "$dir" "$log" "$@"; fi
}

# ---------------------------------------------------------------------------------------------
step "1/6 Emptying $INC_REL"
: > "$INC"

# ---------------------------------------------------------------------------------------------
step "2/6 Parsing the full build dir; looking for bbappends without a recipe"
if ! run_in_build "$FULL" "$WORK/parse.log" bitbake -p; then
    if grep -q "No recipes in .* available for:" "$WORK/parse.log"; then
        sed -n '/No recipes in .* available for:/,/^$/p' "$WORK/parse.log" | grep -E '^ +/.*\.bbappend' \
            | sed 's/^ *//' > "$WORK/orphans.txt"
        echo "bbappends without a recipe: $(wc -l < "$WORK/orphans.txt")"
        if [ "$REMOVE_ORPHANS" -eq 1 ]; then
            # only files inside this checkout can be removed
            while IFS= read -r f; do
                f=$(realpath -m -- "$f")   # bitbake prints paths with ".." (TOPDIR-relative layers)
                case $f in "$META_ROS"/*) git -C "$META_ROS" rm -q -- "$f" ;; *) die "orphan outside meta-ros: $f" ;; esac
            done < "$WORK/orphans.txt"
            echo "Removed them with git rm (not committed). Parsing again."
            run_in_build "$FULL" "$WORK/parse2.log" bitbake -p || { tail -20 "$WORK/parse2.log" >&2; die "parse still fails after removing orphans"; }
        else
            cat "$WORK/orphans.txt" >&2
            die "bbappends without a recipe (the sync removed the recipes); rerun with -r to git rm them"
        fi
    else
        tail -20 "$WORK/parse.log" >&2
        die "bitbake -p failed in $FULL (log: $WORK/parse.log)"
    fi
fi

# ---------------------------------------------------------------------------------------------
step "3/6 Dumping the full configuration"
run_in_build "$FULL" "$WORK/dump-full.log" python3 "$GENERATOR" dump "$WORK/full.json" \
    || { tail -20 "$WORK/dump-full.log" >&2; die "full dump failed"; }
[ -s "$WORK/full.json" ] || die "full dump is empty"

# ---------------------------------------------------------------------------------------------
step "4/6 Creating the minimal build dir and dumping it"
mkdir -p "$MIN/conf"
cp "$FULL"/conf/*.conf "$FULL"/conf/templateconf.cfg "$MIN/conf/" 2>/dev/null || true
python3 - "$FULL/conf/bblayers.conf" "$MIN/conf/bblayers.conf" "$FULL" "$KEEP_RE" <<'PY' || die "cannot write the minimal bblayers.conf"
import os, re, sys
src, dst, full, keep = sys.argv[1:5]
text = open(src).read()
m = re.search(r'^(BBLAYERS\s*\??=\s*")(.*?)"', text, re.S | re.M)
if not m:
    sys.exit("no BBLAYERS in " + src)
layers = []
for tok in m.group(2).replace('\\\n', ' ').split():
    path = os.path.normpath(tok.replace('${TOPDIR}', full))
    if re.search(keep, path + '/'):
        layers.append(path)
if not layers:
    sys.exit("the -k pattern kept no layers")
new = 'BBLAYERS ?= " \\\n' + ' \\\n'.join('    ' + l for l in layers) + '"\n'
rest = text[:m.start()] + text[m.end():]
open(dst, 'w').write(new + rest)
PY
grep -q '^BBLAYERS' "$MIN/conf/bblayers.conf" || die "minimal bblayers.conf has no BBLAYERS"
# a machine from an optional BSP layer is not available in the minimal configuration
sed -i '/^MACHINE *?\?= /d' "$MIN/conf/local.conf"
echo "MACHINE = \"$MIN_MACHINE\"" >> "$MIN/conf/local.conf"
echo "Minimal layers:"; sed -n '/^BBLAYERS/,/"$/p' "$MIN/conf/bblayers.conf" | sed 's/^/  /'
run_in_build "$MIN" "$WORK/dump-min.log" python3 "$GENERATOR" dump "$WORK/min.json" \
    || { tail -20 "$WORK/dump-min.log" >&2; die "minimal dump failed (log: $WORK/dump-min.log); check -k and -M"; }
[ -s "$WORK/min.json" ] || die "minimal dump is empty"

# ---------------------------------------------------------------------------------------------
step "5/6 Generating $INC_REL"
python3 "$GENERATOR" generate "$WORK/min.json" "$WORK/full.json" > "$WORK/new.inc" \
    || die "generate failed"
grep -q '^ROS_WORLD_SKIP_GROUPS += "unavailable"' "$WORK/new.inc" || die "generated file looks wrong (no 'unavailable' group)"
cp "$WORK/new.inc" "$INC"
echo "$(grep -c '^SKIP_RECIPE' "$INC") SKIP_RECIPE entries"

# ---------------------------------------------------------------------------------------------
if [ "$VERIFY" -eq 1 ]; then
    step "6/6 Verifying: bitbake -n -k $PACKAGEGROUP"
    for pair in "full:$FULL" "minimal:$MIN"; do
        name=${pair%%:*}; dir=${pair#*:}
        rc=0
        run_timed "$dir" "$WORK/verify-$name.log" bitbake -n -k "$PACKAGEGROUP" || rc=$?
        if [ $rc -eq 124 ]; then
            # a dry run that reached task execution has resolved every dependency; a timeout there is not a failure
            grep -q 'Running task' "$WORK/verify-$name.log" || die "verification timed out in the $name configuration"
        elif [ $rc -ne 0 ]; then
            grep -E '^ERROR|Missing or unbuildable' "$WORK/verify-$name.log" | head -20 >&2
            die "verification failed in the $name configuration (log: $WORK/verify-$name.log)"
        fi
        if grep -qE '^ERROR|Missing or unbuildable' "$WORK/verify-$name.log"; then
            grep -E '^ERROR|Missing or unbuildable' "$WORK/verify-$name.log" | head -20 >&2
            die "verification reported errors in the $name configuration"
        fi
        echo "  $name configuration: OK"
    done
else
    step "6/6 Verification skipped (-n)"
fi

DONE=1
echo
echo "Done. Review and commit:"
echo "  git -C $META_ROS status --short"
echo "If $PACKAGEGROUP still needs changes, see docs/regenerating-skip-files.md (step 5)."
