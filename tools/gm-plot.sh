#!/bin/bash
# gm-plot.sh: plots (lib/plot_manager.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool plot_manager.py "$@"
