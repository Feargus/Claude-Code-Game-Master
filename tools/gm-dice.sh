#!/bin/bash
# gm-dice.sh: plain dice (lib/dice.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool dice.py "$@"
