#!/bin/bash
# gm-search.sh: the source book's passages on a question (lib/book_search.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool book_search.py "$@"
