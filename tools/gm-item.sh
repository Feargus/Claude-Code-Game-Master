#!/bin/bash
# gm-item.sh: items changing hands (lib/items.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool items.py "$@"
