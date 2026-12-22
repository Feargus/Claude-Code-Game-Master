#!/bin/bash
# gm-glossary.sh: the world's own words (lib/glossary.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool glossary.py "$@"
