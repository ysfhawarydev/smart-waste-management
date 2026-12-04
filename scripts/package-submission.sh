#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

repo=(git --git-dir=.wasteflow-git --work-tree=.)
milestone=$("${repo[@]}" rev-parse --verify HEAD)
short=$("${repo[@]}" rev-parse --short=12 "$milestone")
name="WasteFlow-$short"
mkdir -p submission
archive=$(mktemp "submission/$name.XXXXXX")
trap 'rm -f -- "$archive"' EXIT
"${repo[@]}" archive --format=tar --prefix="$name/" "$milestone" | gzip -n > "$archive"
mv -- "$archive" "submission/$name.tar.gz"
(cd submission && sha256sum "$name.tar.gz" > "$name.tar.gz.sha256")
printf 'Source: %s\nArchive: submission/%s.tar.gz\n' "$milestone" "$name"
