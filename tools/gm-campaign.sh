#!/bin/bash
# gm-campaign.sh: campaigns (lib/campaign_manager.py; how to use it: --help)
source "$(dirname "$0")/common.sh"
run_tool campaign_manager.py "$@"
