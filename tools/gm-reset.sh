#!/bin/bash
# gm-reset.sh: a fresh start for the active campaign (lib/campaign_reset.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool campaign_reset.py "$@"
