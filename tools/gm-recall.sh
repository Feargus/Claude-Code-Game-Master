#!/bin/bash
# gm-recall.sh: semantic recall (lib/semantic_recall.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool semantic_recall.py "$@"
