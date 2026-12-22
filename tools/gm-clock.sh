#!/bin/bash
# gm-clock.sh: clocks (lib/threat_clocks.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool threat_clocks.py "$@"
