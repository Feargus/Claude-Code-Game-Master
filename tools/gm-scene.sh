#!/bin/bash
# gm-scene.sh: who is in the scene (lib/scene_manager.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool scene_manager.py "$@"
