#!/bin/bash
# gm-player.sh: the player character (lib/player_manager.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool player_manager.py "$@"
