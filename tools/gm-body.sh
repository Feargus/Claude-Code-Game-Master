#!/bin/bash
# gm-body.sh: wounds, armor and cyberware (lib/body.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool body.py "$@"
