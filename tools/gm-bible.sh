#!/bin/bash
# gm-bible.sh - The world bible: what the world is and how it is told (wrapper for world_bible.py)
#
#   gm-bible.sh write <<'EOF'   some of its fields or all of them, as JSON; the others stay:
#   {"name": "...", "premise": "...", "genre_bend": "...", "tone": "...", "themes": ["..."],
#    "voice": {"narration": "...", "style": "...", "sample_passages": ["..."]},
#    "glossary": {"<term>": {"description": "..."}}, "currency": "<the money, plural>"}
#   EOF
#   gm-bible.sh show            all of it, as text
#   gm-bible.sh review          the draft to show the player before play: with the factions and rules
#   gm-bible.sh confirm         the player approved it

source "$(dirname "$0")/common.sh"

if [ "$#" -lt 1 ] || [ "$1" = "help" ] || [ "$1" = "-h" ] || [ "$1" = "--help" ]; then
    sed -n '4,11p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
fi

require_active_campaign

$PYTHON_CMD "$LIB_DIR/world_bible.py" "$@"
