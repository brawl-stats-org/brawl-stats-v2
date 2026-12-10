#!/usr/bin/env bash
# Mutation-test one module or package, from anywhere:
#   pipelines/scripts/mutate.sh reference/derive/pipeline.py
#   pipelines/scripts/mutate.sh pipelines/src/reference/derive
# Starts from an empty .mutants/ so browse lists only this module's survivors
# (docs/decisions/0004-testing-policy.md).
set -euo pipefail

if [[ $# -ne 1 ]]; then
    echo "usage: $0 <path under pipelines/src, e.g. reference/derive/pipeline.py>" >&2
    exit 1
fi

root=$(cd "$(dirname "$0")/../.." && pwd)
module=${1#pipelines/}
module=${module#src/}
module=${module%/}
module=${module%.py}
glob="${module//\//.}.*"

rm -rf "$root/.mutants"
cd "$root/pipelines"
uv run mutmut run "$glob"
uv run mutmut browse
