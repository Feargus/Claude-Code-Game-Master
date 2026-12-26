#!/bin/bash
# gm-news.sh: the news of the world (lib/news.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool news.py "$@"
