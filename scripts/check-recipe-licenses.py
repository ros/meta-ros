#!/usr/bin/env python3
"""List matching LICENSE assignments in generated recipes and bbappends.

Run from the repository root with ``scripts/check-recipe-licenses.py``.
"""

import re
import sys
from pathlib import Path

LICENSE_RE = re.compile(r"""^\s*LICENSE\s*=\s*(["'])(.*?)\1(?:\s*(?:#.*)?)?$""")
VERSION_RE = re.compile(r"_(?=\d)")


def recipe_name(path):
    """Return a recipe filename without its version suffix."""
    stem = path.name.rsplit(".", 1)[0].removesuffix("_%")
    return VERSION_RE.split(stem, maxsplit=1)[0]


def license_value(path):
    for line in path.read_text(encoding="utf-8").splitlines():
        match = LICENSE_RE.match(line)
        if match:
            return match.group(2)
    return None


def paired_directories(root):
    for layer in sorted(root.glob("meta-*")):
        generated = {
            directory.name.removeprefix("generated-recipes"): directory
            for directory in layer.glob("generated-recipes*")
            if directory.is_dir()
        }
        bbappends = {
            directory.name.removeprefix("recipes-bbappends"): directory
            for directory in layer.glob("recipes-bbappends*")
            if directory.is_dir()
        }
        for suffix, generated_dir in sorted(generated.items()):
            if suffix in bbappends:
                yield generated_dir, bbappends[suffix]


def recipe_index(directory, extension):
    index = {}
    for path in directory.rglob(f"*{extension}"):
        index.setdefault(recipe_name(path), []).append(path)
    return index


def main():
    root = Path(__file__).resolve().parent.parent
    matches_by_layer = {}
    ambiguous_by_layer = {}

    for generated_dir, bbappend_dir in paired_directories(root):
        generated = recipe_index(generated_dir, ".bb")
        bbappends = recipe_index(bbappend_dir, ".bbappend")

        for name, generated_paths in sorted(generated.items()):
            matching_bbappends = bbappends.get(name, [])
            if not matching_bbappends:
                continue

            for generated_path in generated_paths:
                generated_license = license_value(generated_path)
                if generated_license is None:
                    continue

                exact_match = [
                    path
                    for path in matching_bbappends
                    if path.stem == generated_path.stem
                ]
                same_directory = [
                    path
                    for path in matching_bbappends
                    if path.parent.name == generated_path.parent.name
                ]
                candidates = (
                    same_directory
                    if len(same_directory) == 1
                    else exact_match or matching_bbappends
                )
                if len(candidates) != 1:
                    layer_name = generated_path.relative_to(root).parts[0]
                    ambiguous_by_layer.setdefault(layer_name, []).append(
                        (generated_path, candidates)
                    )
                    continue

                bbappend_path = candidates[0]
                if license_value(bbappend_path) == generated_license:
                    layer_name = generated_path.relative_to(root).parts[0]
                    matches_by_layer.setdefault(layer_name, []).append(
                        (generated_path, bbappend_path, generated_license)
                    )

    for layer_name, matches in sorted(matches_by_layer.items()):
        print(f"{layer_name} ({len(matches)} matches)")
        for generated_path, bbappend_path, license_ in matches:
            print(f"  {generated_path.relative_to(root)}")
            print(f"    LICENSE:  {license_}")
            print(f"    bbappend: {bbappend_path.relative_to(root)}")

    if not matches_by_layer:
        print("No matching LICENSE values found.")

    for layer_name, ambiguous in sorted(ambiguous_by_layer.items()):
        print(
            f"{layer_name}: skipped {len(ambiguous)} recipes with ambiguous "
            "bbappend matches.",
            file=sys.stderr,
        )
    return 1 if ambiguous_by_layer else 0


if __name__ == "__main__":
    sys.exit(main())
