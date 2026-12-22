#!/bin/bash
# gm-consequence.sh: consequences (lib/consequence_manager.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool consequence_manager.py "$@"
