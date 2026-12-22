#!/bin/bash
# gm-overview.sh: the campaign in numbers (lib/world_stats.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool world_stats.py "$@"
