#!/bin/bash
# gm-faction.sh: factions (lib/factions.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool factions.py "$@"
