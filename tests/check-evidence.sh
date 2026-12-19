#!/usr/bin/env bash
set -euo pipefail

[[ "$EVIDENCE" == tests/fixture/target/ci-evidence ]]
for file in lcov.info sbom.cdx.json semgrep.json; do
  test -s "$EVIDENCE/$file"
done
