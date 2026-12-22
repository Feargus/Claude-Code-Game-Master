#!/usr/bin/env python3
"""The commands for the player character's conditions (gm-condition.sh): blinded, grappled,
exhausted. They are on the sheet (player_manager.py); what each one does is the
gm-conditions skill's."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))


def build_parser():
    from cli_output import Parser
    parser = Parser(
        "gm-condition.sh", "the player character's conditions (blinded, grappled, exhausted).",
        notes="No command takes a name: a campaign has one player character. An enemy's, in a fight: "
              "gm-combat.sh.")
    sub = parser.add_subparsers(dest="action")
    p = sub.add_parser("add", help="they have it from now on")
    p.add_argument("condition", help="one or two words")
    p = sub.add_parser("remove", help="they don't have it any more")
    p.add_argument("condition", help="as it is on the sheet")
    sub.add_parser("check", help="the ones they have")
    return parser


def main():
    from player_manager import PlayerManager
    args = build_parser().parse_args()
    action = "list" if args.action == "check" else args.action
    if not PlayerManager().modify_condition(action, getattr(args, "condition", None)).get("success"):
        sys.exit(1)


if __name__ == "__main__":
    main()
