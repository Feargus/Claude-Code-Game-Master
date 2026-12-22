#!/bin/bash
# gm-combat.sh: a fight's state (lib/combat_manager.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool combat_manager.py "$@"
