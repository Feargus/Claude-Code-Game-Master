#!/bin/bash
# gm-mob.sh: kinds of enemy (lib/stat_block.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool stat_block.py "$@"
