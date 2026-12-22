#!/bin/bash
# gm-npc.sh: NPCs (lib/npc_manager.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool npc_manager.py "$@"
