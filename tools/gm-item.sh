#!/bin/bash
# gm-item.sh - Items changing hands (wrapper for items.py)
#
#   gm-item.sh give "<item>" <from> <to> [--into gear|inventory] [--concealed] [--note "<where>"]
#       from and to: player, an NPC, a place, or here (the current place). The item moves
#       whole, so it exists once. A person gets it in their inventory unless --into gear,
#       or --concealed (on them, hidden); a place keeps it in sight unless --concealed.
#   gm-item.sh rename "<item>" "<new name>" [--with <whose>]
#       its state changed (a key that went live): a new name where it is, still one item;
#       --with player, an NPC or a place when more than one has an item by that name.
#   gm-item.sh describe "<item>" "<note>" [--with <whose>]
#       a new note where it is: at a place, where in it; on a person, a word about it
#       ("" takes it off); found as rename finds it.

source "$(dirname "$0")/common.sh"

if [ "$#" -lt 1 ] || [ "$1" = "help" ] || [ "$1" = "-h" ] || [ "$1" = "--help" ]; then
    sed -n '4,13p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
fi

require_active_campaign

$PYTHON_CMD "$LIB_DIR/items.py" "$@"
