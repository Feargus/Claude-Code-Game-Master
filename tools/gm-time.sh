#!/bin/bash
# gm-time.sh: the in-game time (lib/time_manager.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool time_manager.py "$@"
