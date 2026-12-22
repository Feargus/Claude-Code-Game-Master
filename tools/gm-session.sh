#!/bin/bash
# gm-session.sh: the session (lib/session_manager.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool session_manager.py "$@"
