#!/bin/bash
# gm-condition.sh: their conditions (lib/conditions.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool conditions.py "$@"
