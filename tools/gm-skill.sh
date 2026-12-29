#!/bin/bash
# gm-skill.sh: the skills this world has, and new ones of its own (lib/skills.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool skills "$@"
