#!/bin/bash
# gm-rule.sh: the world's own rules (lib/world_rules.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool world_rules.py "$@"
