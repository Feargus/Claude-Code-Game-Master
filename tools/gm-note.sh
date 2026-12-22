#!/bin/bash
# gm-note.sh: facts (lib/note_manager.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool note_manager.py "$@"
