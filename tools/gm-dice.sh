#!/bin/bash
# gm-dice.sh - Dice for the moment (thin wrapper for dice.py)
#
#   gm-dice.sh "<dice>" --for "<what the results mean>"
#       Roll and print the sum with what it means: 1d20, 1d20+5, 2d6, d6, 2d6+1d4-1.
#       --for is required, set before the roll ("the rope snaps on 1-2"); the roll and
#       it go to the campaign's dice.log.
#
# For a one-off chance in the story (does the frayed rope hold: it snaps on 1-2 of a
# d6; how long a storm lasts: "hours = the roll"). A chance the world has
# as a rule, read the same way every time, rolls with gm-rule.sh roll instead.
# An action someone takes is a skill contest (gm-skill-contest.sh), never this.

source "$(dirname "$0")/common.sh"

if [ "$#" -eq 0 ] || [ "$1" = "-h" ] || [ "$1" = "--help" ]; then
    echo "Usage: gm-dice.sh \"<dice>\" --for \"<what the results mean>\""
    echo "  e.g. gm-dice.sh \"1d6\" --for \"Aurelio is home on 1-4\"; dice: 1d20, 1d20+5, 2d6, d6, 2d6+1d4-1"
    echo "  One-off chance in the story. A world rule's roll: gm-rule.sh roll. An action: gm-skill-contest.sh."
    [ "$#" -eq 0 ] && exit 1
    exit 0
fi
$PYTHON_CMD "$LIB_DIR/dice.py" "$@"
