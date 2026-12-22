#!/bin/bash
# gm-lore.sh: the source book on a place (lib/loremaster.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool loremaster.py "$@"
