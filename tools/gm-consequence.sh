#!/bin/bash
# gm-consequence.sh - Consequence tracking (thin wrapper for consequence_manager.py)

source "$(dirname "$0")/common.sh"

usage() {
    cat <<'TEXT'
Usage: gm-consequence.sh <action> [args]

Actions:
  add "<what happens>" ["<trigger in words>"] [triggers] [its fact] [effects]
                                 - Add a consequence
  tick                           - Fire the waiting consequences that match the current scene
                                   (auto on move/time). A consequence fires once.
  check                          - List pending consequences
  fire <id> [--by <fact id>] [--reason "..."]
                                 - Fire a consequence by hand (its condition happened)
  resolve <id>                   - Resolve a fired consequence (once it has played out)
  edit <id> "<what happens>"     - Reword a waiting one (a clock's outcome too) when the
                                   story has moved on; its triggers and effects stay
  rearm <id>                     - A fired consequence waits again (the moment was wrong)
  log                            - Why things fired
  list-resolved                  - List resolved consequences
  (an id may be shortened to a unique prefix, e.g. the 4 characters the brief shows)

add:
  "<what happens>"      the text the GM sees when it fires
  "<trigger in words>"  optional with --trigger-type, for people reading it; no script
                        matches on it. Without --trigger-type it becomes an on_fact
                        trigger: semantic recall names it when a recorded fact may
                        trigger it, and the GM fires it by judgment
  Triggers (repeat --trigger-type/--match pairs: the first to match fires it, and the
  others then no longer do):
    --trigger-type on_location --match "<place>"         (a known place, exactly; a site: each of
                                                          its locations too, but not the places
                                                          beside it: give each its own trigger)
    --trigger-type on_npc      --match "<NPC>"           (a known NPC, in the scene: the party or
                                                          gm-scene.sh enter)
    --trigger-type on_time     --match noon              (a time-of-day word = its hours on the
                                                          game clock: small hours 01-05, dawn 05-07,
                                                          morning 07-11, noon 11-13, afternoon 13-17,
                                                          evening 17-19, dusk 19-21, night 21-23,
                                                          midnight 23-01; not a date. Any time after
                                                          dark: night, midnight and small hours,
                                                          each its own trigger)
    --trigger-type on_death    --match "<NPC>" | player  (the moment gm-npc.sh kill or
                                                          gm-player.sh kill records it)
    --trigger-type on_clock    --match "<clock's short name>" | "<short name>:<segment>"
                                                         (full, or reaching that segment: a sign
                                                          on the way)
    --trigger-type on_learn    --match "<who> learns <fact id>" | "<who> learns about <id>"
                                                         (who: player, npc:<name>, street, public
                                                          or anyone; the first time they learn it)
    --trigger-type on_rule     --match "<rule>:<value>" | "<rule>:<value>@<holder>"
                                                         (a world rule's value, reached from either
                                                          side, or a state entered: "Sea level:5",
                                                          "Patience:0@faction:lull",
                                                          "Addiction:hooked@npc:Wren")
    --trigger-type on_fact     --match "<the fact it waits for, in words>"
  Places, NPCs and clocks must exist (add new ones first), except a clock a waiting
  consequence starts (--starts-clock); they are stored as ids (location:<name>,
  npc:<name>, clock:<short name>:<segment>).
  A time limit ("in 2 days") is a clock (gm-clock.sh add), not a trigger.
  How it happens:
    --offscreen              it happens where the character isn't: when it fires, time
                             doesn't stop for it; it goes into the timeline
    --plot "<plot>"          the plot it belongs to (repeatable)
  Its fact (--fact: when it fires, its text is recorded as a fact; write it as the fact):
    --holders <id>           who will know it (repeatable: whoever does it or sees it);
    --secret                 or nobody; neither: whoever is there when it fires, nobody
                             off-screen
    --truth wrong|partial --version-of <fact id>
                             a lie or half of it (a rumour about a plan: a version of the
                             plan's fact)
    --about <id>, --at "<place>"
    One fact per consequence: versions for different people are consequences of their
    own. A clock's outcome with a fact: add it with --trigger-type on_clock --match
    "<clock>:<last segment>" (the clock's own --consequence takes no fact).
  Effects, carried out when it fires:
    --starts-clock "<short name>" [--clock-text "<what it is about>"] [--clock-segments N] [--clock-on time|event]
                   [--clock-due-in 3d | --clock-due "YYYY-MM-DD HH:MM"] [--clock-consequence "..."]
                             (signs on that clock can be added at once, before it exists)
    --tells <fact id> [--tells <fact id>...] --to <holder> [--to <holder>...]
                             (each holder learns each fact)
    --rule-effect '<json>'   a world rule's effect, as a rule's result has it, with "of":
                   '{"change": "Standing", "of": "faction:police", "by": -4}'
                   '{"rate_of": "Standing", "of": "faction:kin", "shift": 1}'  (repeatable)

Examples:
  gm-consequence.sh add "Dekker's crew leans on Auntie Ro" "next time he's at the stall" \
      --trigger-type on_location --match "The Lantern noodle stall"
  gm-consequence.sh add "Patrols double on the Mile and the stations check IDs" \
      "the crackdown is halfway" --trigger-type on_clock --match "Crackdown:2" \
      --offscreen --fact --holders street
  gm-consequence.sh add "The crackdown sweeps the Mile" "the Crackdown clock runs out" \
      --trigger-type on_clock --match "Crackdown"
  gm-consequence.sh add "Word gets out" "the job goes loud" \
      --starts-clock "Vendetta" --clock-segments 3 --clock-on event
  gm-consequence.sh add "The Palimpsest hunt him" "they hear of him" \
      --trigger-type on_learn --match "npc:Sister Lacuna learns about player"
  gm-consequence.sh add "The witness reaches the Palimpsest" "the Witness clock runs out" \
      --trigger-type on_clock --match "Witness" --tells f42 --to "npc:Sister Lacuna"
  gm-consequence.sh add "The Fork bargains" "someone is alone with the chip" \
      --trigger-type on_fact --match "someone is alone with the chip"
  gm-consequence.sh fire ab12 --by f17
  gm-consequence.sh resolve ab12
TEXT
}

if [ "$#" -lt 1 ]; then
    usage
    exit 1
fi

require_active_campaign

ACTION="$1"
shift

case "$ACTION" in
    add)
        if [ "$#" -lt 2 ]; then
            usage
            exit 1
        fi
        DESC="$1"; TRIG="$2"; shift 2
        $PYTHON_CMD "$LIB_DIR/consequence_manager.py" add "$DESC" "$TRIG" "$@"
        ;;

    check)
        $PYTHON_CMD "$LIB_DIR/consequence_manager.py" check "$@"
        ;;

    tick)
        $PYTHON_CMD "$LIB_DIR/consequence_manager.py" tick
        ;;

    log)
        $PYTHON_CMD "$LIB_DIR/consequence_manager.py" log
        ;;

    edit)
        if [ "$#" -lt 2 ]; then
            echo "Usage: gm-consequence.sh edit <id> \"<what happens>\""
            exit 1
        fi
        $PYTHON_CMD "$LIB_DIR/consequence_manager.py" edit "$1" "$2"
        ;;

    rearm)
        if [ "$#" -lt 1 ]; then
            echo "Usage: gm-consequence.sh rearm <id>"
            exit 1
        fi
        $PYTHON_CMD "$LIB_DIR/consequence_manager.py" rearm "$@"
        ;;

    fire)
        if [ "$#" -lt 1 ]; then
            echo "Usage: gm-consequence.sh fire <id> [--reason \"what happened\"]"
            exit 1
        fi
        $PYTHON_CMD "$LIB_DIR/consequence_manager.py" fire "$@"
        ;;

    resolve)
        if [ "$#" -lt 1 ]; then
            echo "Usage: gm-consequence.sh resolve <id>"
            exit 1
        fi
        $PYTHON_CMD "$LIB_DIR/consequence_manager.py" resolve "$1"
        ;;

    list-resolved)
        $PYTHON_CMD "$LIB_DIR/consequence_manager.py" list-resolved
        ;;

    *)
        echo "Unknown action: $ACTION"
        echo "Valid actions: add, check, tick, log, edit, rearm, fire, resolve, list-resolved"
        exit 1
        ;;
esac

# Propagate Python exit code
exit $?
