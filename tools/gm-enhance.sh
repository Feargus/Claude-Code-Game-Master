#!/bin/bash
# gm-enhance.sh: what the source book says of what is on record (lib/entity_enhancer.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool entity_enhancer.py "$@"
