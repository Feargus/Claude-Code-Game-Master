#!/bin/bash
# gm-extract.sh: a book made ready for play (lib/agent_extractor.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool agent_extractor.py "$@"
