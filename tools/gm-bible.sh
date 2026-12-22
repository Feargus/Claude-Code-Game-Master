#!/bin/bash
# gm-bible.sh: the world bible (lib/world_bible.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool world_bible.py "$@"
