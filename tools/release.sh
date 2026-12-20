#!/bin/bash
# A release's archive and checksum, built from its tag:
#
#   tools/release.sh 0.1.0
#
# The archive is `git archive` of the tag v<version>, so anyone can build it
# again from the tag and compare. Both files go to dist/, which git ignores.
set -euo pipefail
version=${1:?usage: tools/release.sh <version>}
cd "$(dirname "$0")/.."
tag="v$version"
name="edgedash-device-$version"

git rev-parse -q --verify "refs/tags/$tag" >/dev/null \
    || { echo "There is no tag $tag." >&2; exit 1; }
in_code=$(git show "$tag:edge_setup.py" | sed -n 's/^VERSION = "\(.*\)"$/\1/p')
[ "$in_code" = "$version" ] \
    || { echo "edge_setup.py in $tag says VERSION = \"$in_code\", not $version." >&2; exit 1; }
git show "$tag:CHANGELOG.md" | grep -q "^## $version " \
    || { echo "CHANGELOG.md in $tag has no section for $version." >&2; exit 1; }

mkdir -p dist
git archive --format=tar.gz --prefix="$name/" -o "dist/$name.tar.gz" "$tag"
cd dist
sha256sum "$name.tar.gz" > SHA256SUMS
cat SHA256SUMS
