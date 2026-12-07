#!/bin/bash
# gm-bible.sh - The world bible (wrapper for world_bible.py)
#
#   gm-bible.sh validate    whether it has everything it needs, and what is missing
#   gm-bible.sh show        all of it: name, tone, themes, voice, money, words, places
#   gm-bible.sh review      the draft to show the player before play
#   gm-bible.sh confirm     the player approved it: play may start

source "$(dirname "$0")/common.sh"

if [ "$#" -lt 1 ] || [ "$1" = "help" ] || [ "$1" = "-h" ] || [ "$1" = "--help" ]; then
    sed -n '4,7p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
fi

require_active_campaign

$PYTHON_CMD "$LIB_DIR/world_bible.py" "$@"
