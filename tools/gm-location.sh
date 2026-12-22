#!/bin/bash
# gm-location.sh: places and their exits (lib/location_manager.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool location_manager.py "$@"
