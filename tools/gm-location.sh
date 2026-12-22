#!/bin/bash
# gm-location.sh - Location management (thin wrapper for location_manager.py)

source "$(dirname "$0")/common.sh"

if [ "$#" -lt 1 ]; then
    echo "Usage: gm-location.sh <action> [args]"
    echo ""
    echo "Actions:"
    echo "  add <name> <position> [<description>] --exit <place> <how>... [--alias <short name>]..."
    echo "      [--no-alias] [--another]       - Add a new location: where it is, and what it"
    echo "                                       is like in a sentence or two. Without one it is"
    echo "                                       a sketch: a move there waits until it is"
    echo "                                       described (on disk before it is narrated). --exit: its"
    echo "                                       way to a place on record and how one gets there (a"
    echo "                                       location in a site needs none). Aliases: shorter"
    echo "                                       names the story will use, e.g. \"the Yard\""
    echo "  alias <name> <alias>... [--remove <alias>]"
    echo "                                     - Add or remove a location's shorter names"
    echo "  presence <site> [<faction>=N]... [--remove <faction>]"
    echo "                                     - Factions' presence at a site and in all its"
    echo "                                       locations, 0 (not there: an enemy's"
    echo "                                       headquarters) to 5 (they run it); without"
    echo "                                       values: show it"
    echo "  connect <from> <to> <how>          - A way that was forgotten, or that an event made (a"
    echo "                                       wall blown open), never because the player needs"
    echo "                                       one; between sites or locations in a site"
    echo "                                       (\"<Site>#<Location>\"). New words for one there is."
    echo "                                       No trip takes one whose <how> begins with \"hidden\""
    echo "                                       (a secret way) until it is found and gets new words"
    echo "  block <from> <to> <why>            - Nobody can take that exit now: a trip stops before"
    echo "                                       it. <why>: what one finds there"
    echo "  unblock <from> <to>                - It is open again"
    echo "  describe <name> <description>      - Replace the description with a fuller one"
    echo "                                       (prints the old one)"
    echo "  item add|remove <name> <item> [--concealed] [--note <where in it>]"
    echo "                                     - What the story left or hid here, not all"
    echo "                                       that is there (handed over: gm-item.sh give)"
    echo "  show <name> (or get <name>)        - The place's card: where it is, its other"
    echo "                                       names, what a move there prints"
    echo "  list                               - List all locations"
    echo "  connections <name>                 - Its exits, one line"
    echo ""
    echo "Examples:"
    echo "  gm-location.sh add \"Volcano Temple\" \"north of village\" \"Black obsidian steps up into fog\" --exit \"Village\" \"a rocky path\""
    echo "  gm-location.sh block \"Village\" \"Volcano Temple\" \"a rockfall fills the gorge\""
    echo "  gm-location.sh describe \"Volcano Temple\" \"Black obsidian steps up into fog; a cold draught from the doors\""
    exit 1
fi

require_active_campaign

ACTION="$1"
shift

case "$ACTION" in
    add)
        if [ "$#" -lt 2 ]; then
            echo "Usage: gm-location.sh add <name> <position> [<description>] --exit <place> <how>... [--alias <short name>]... [--no-alias] [--another]"
            exit 1
        fi
        $PYTHON_CMD "$LIB_DIR/location_manager.py" add "$@"
        ;;

    alias)
        if [ "$#" -lt 1 ]; then
            echo "Usage: gm-location.sh alias <name> <alias>... [--remove <alias>]..."
            exit 1
        fi
        $PYTHON_CMD "$LIB_DIR/location_manager.py" alias "$@"
        ;;

    presence)
        if [ "$#" -lt 1 ]; then
            echo "Usage: gm-location.sh presence <site> [<faction>=N]... [--remove <faction>]"
            exit 1
        fi
        $PYTHON_CMD "$LIB_DIR/location_manager.py" presence "$@"
        ;;

    connect)
        if [ "$#" -lt 3 ]; then
            echo "Usage: gm-location.sh connect <from> <to> <how>"
            exit 1
        fi
        $PYTHON_CMD "$LIB_DIR/location_manager.py" connect "$1" "$2" "$3"
        ;;

    block|unblock)
        $PYTHON_CMD "$LIB_DIR/location_manager.py" "$ACTION" "$@"
        ;;

    describe)
        if [ "$#" -lt 2 ]; then
            echo "Usage: gm-location.sh describe <name> <description>"
            exit 1
        fi
        $PYTHON_CMD "$LIB_DIR/location_manager.py" describe "$1" "$2"
        ;;

    item)
        if [ "$#" -lt 3 ]; then
            echo "Usage: gm-location.sh item add|remove <name> <item> [--concealed] [--note <where in it>]"
            exit 1
        fi
        $PYTHON_CMD "$LIB_DIR/location_manager.py" item "$@"
        ;;

    get|show)
        if [ "$#" -lt 1 ]; then
            echo "Usage: gm-location.sh get <name>"
            exit 1
        fi
        $PYTHON_CMD "$LIB_DIR/location_manager.py" get "$1"
        ;;

    list)
        echo "Locations"
        echo "========="
        $PYTHON_CMD "$LIB_DIR/location_manager.py" list
        ;;

    connections)
        if [ "$#" -lt 1 ]; then
            echo "Usage: gm-location.sh connections <name>"
            exit 1
        fi
        $PYTHON_CMD "$LIB_DIR/location_manager.py" connections "$1"
        ;;

    *)
        echo "Unknown action: $ACTION"
        echo "Valid actions: add, alias, presence, connect, block, unblock, describe, item, show (get), list, connections"
        exit 1
        ;;
esac

# Propagate Python exit code
exit $?
