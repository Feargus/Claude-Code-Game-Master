#!/bin/bash
# gm-skill-contest.sh: skill contests (lib/skill_contest.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool skill_contest.py "$@"
