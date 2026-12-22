#!/bin/bash
# gm-session.sh - Session management (thin wrapper for session_manager.py)

source "$(dirname "$0")/common.sh"

show_usage() {
    echo "Usage: gm-session.sh <action> [args]"
    echo ""
    echo "Session Actions:"
    echo "  move <location> [--takes <duration>] [--through [\"<name>\"]] [--around] [--cut]"
    echo "                           - The party goes to a recorded, described place, the shortest"
    echo "                             way over the exits on record; the output says which. The"
    echo "                             trip stops where something happens on the way: a consequence"
    echo "                             waiting there, a blocked exit, something to play now"
    echo "                             (--through \"<name>\": not for that, as gm-time.sh advance)."
    echo "                             --takes 20m: the travel time; --around: the character knows"
    echo "                             what is blocked and avoids it; --cut: no trip, the story"
    echo "                             goes on there (a new character, a jump)"
    echo "  context                  - The brief: everything to play from (the start of a session);"
    echo "                             for a campaign from a book, what the book says of the place"
    echo "  choices [on|off|toggle]  - The action menu (three numbered options) on or off (no arg: show state)"
    echo "  header                   - The header: the last line of a reply in play, from the records"
    echo "  opening <<'EOF' <json> EOF - Set up a new campaign's first scene in one go: place, exits,"
    echo "                             NPCs, the plot and its hook, facts, clocks (lib/opening.py)"
    echo "  world-tick <<'EOF' <json> EOF - Record off-screen developments: a fact each, optionally a"
    echo "                             consequence and/or clock (warns if >3, rollback-able)"
    echo "  world-tick-rollback      - Undo the most recent world tick"
    echo "  world-tick-log           - Show world-tick history"
    echo ""
    echo "Example:"
    echo "  gm-session.sh context"
}

if [ "$#" -lt 1 ]; then
    show_usage
    exit 1
fi

ACTION="$1"
shift

# Every action the case below handles, in one place: the guard and the
# unknown-action message both read this, so they cannot drift apart.
VALID_ACTIONS="move context choices header opening world-tick world-tick-rollback world-tick-log"

is_valid_action() {
    local valid
    for valid in $VALID_ACTIONS; do
        [ "$valid" = "$ACTION" ] && return 0
    done
    return 1
}

# Usage and a mistyped verb are answered before the guard — a typo should report
# itself as a typo, not as a missing campaign. Everything else reads state.
case "$ACTION" in
    help|--help|-h)
        show_usage
        exit 0
        ;;
esac

if is_valid_action; then
    require_active_campaign
else
    echo "Unknown action: $ACTION"
    echo "Valid actions: $VALID_ACTIONS"
    exit 1
fi

case "$ACTION" in
    opening)
        # A new campaign's first scene, all or nothing, through the normal functions.
        $PYTHON_CMD "$LIB_DIR/opening.py" "$@"
        ;;

    world-tick)
        # Persist GM-proposed off-screen developments (all applied, warn if >cap, rollback-able).
        $PYTHON_CMD "$LIB_DIR/world_tick.py" apply "$@"
        ;;

    world-tick-rollback)
        $PYTHON_CMD "$LIB_DIR/world_tick.py" rollback "$@"
        ;;

    world-tick-log)
        $PYTHON_CMD "$LIB_DIR/world_tick.py" history "$@"
        ;;

    move)
        # The trip, from place to place (lib/travel.py): what it prints ends with the card
        # of the new place. 3: it stopped between two places, so there is no new scene.
        $PYTHON_CMD "$LIB_DIR/travel.py" "$@"
        RESULT=$?
        if [ $RESULT -eq 3 ]; then exit 0; fi
        if [ $RESULT -ne 0 ]; then exit $RESULT; fi

        # A campaign from a book: what the book says of the place the party is at now.
        PLACE=$($PYTHON_CMD "$LIB_DIR/session_manager.py" location 2>/dev/null)

        # Grounded lore brief on FIRST visit to a place with retained book text.
        # The loremaster cache gates this: revisits are silent, so the deep read
        # fires once per location. (--full is the GM's explicit follow-up.)
        CAMPAIGN_DIR=$(bash "$TOOLS_DIR/gm-campaign.sh" path 2>/dev/null)
        if [ -f "$CAMPAIGN_DIR/source/current-document.txt" ]; then
            # ponytail: grep-for-key on the JSON cache, jq-free; a false hit just skips one auto-brief
            if ! grep -qF "\"$PLACE\":" "$CAMPAIGN_DIR/loremaster-cache.json" 2>/dev/null; then
                echo ""
                echo "First visit — grounding in the source (gm-lore.sh \"$PLACE\" --full for the whole chapter):"
                $PYTHON_CMD "$LIB_DIR/loremaster.py" "$PLACE" 2>/dev/null || true
            fi
        fi

        # Auto-query RAG for new location context (GM-internal, minimal output)
        if [ -d "$CAMPAIGN_DIR/vectors" ]; then
            echo ""
            # Minimal GM context - silently queries/auto-enhances
            # Note: scene command is quiet when no RAG exists; real errors will show
            CONTEXT=$(bash "$TOOLS_DIR/gm-enhance.sh" scene "$PLACE")
            if [ -n "$CONTEXT" ]; then
                echo "$CONTEXT"
            fi
        fi
        ;;

    context)
        # The brief: one command to load everything the GM needs
        CONTEXT_OUTPUT=$($PYTHON_CMD "$LIB_DIR/session_manager.py" context "$@")
        CONTEXT_STATUS=$?
        echo "$CONTEXT_OUTPUT"
        CONTEXT_CHARS=${#CONTEXT_OUTPUT}
        CONTEXT_TOKENS=$(estimate_tokens_from_chars "$CONTEXT_CHARS")
        log_token_usage "gm-session-context" "output_chars=$CONTEXT_CHARS" "output_tokens_est=$CONTEXT_TOKENS"
        if [ $CONTEXT_STATUS -ne 0 ]; then exit $CONTEXT_STATUS; fi

        # A campaign made from a book: what the book says of the current place
        # (GM-internal; quiet when the book has nothing on it)
        CAMPAIGN_DIR=$(bash "$TOOLS_DIR/gm-campaign.sh" path 2>/dev/null)
        if [ -d "$CAMPAIGN_DIR/vectors" ]; then
            LOCATION=$($PYTHON_CMD "$LIB_DIR/session_manager.py" location 2>/dev/null)
            if [ -n "$LOCATION" ]; then
                BOOK=$(bash "$TOOLS_DIR/gm-enhance.sh" scene "$LOCATION")
                if [ -n "$BOOK" ]; then
                    echo ""
                    echo "$BOOK"
                fi
            fi
        fi
        ;;

    choices)
        $PYTHON_CMD "$LIB_DIR/session_manager.py" choices "$@"
        ;;

    header)
        $PYTHON_CMD "$LIB_DIR/session_manager.py" header "$@"
        ;;
esac

# Propagate Python exit code
exit $?
