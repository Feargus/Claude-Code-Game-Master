"""The commands for the player character's conditions (gm-condition.sh): blinded, grappled,
exhausted. They are on the sheet (player_manager.py); what each one does is the
gm-conditions skill's."""


def build_parser():
    from cli_output import Parser
    from player_manager import PlayerManager
    parser = Parser(
        "gm-condition.sh", "the player character's conditions (blinded, grappled, exhausted).", manager=PlayerManager,
        notes="No command takes a name: a campaign has one player character. An enemy's, in a fight: "
              "gm-combat.sh.")
    sub = parser.add_subparsers(dest="action")
    p = sub.add_parser("add", run=_cmd_change, help="they have it from now on")
    p.add_argument("condition", help="one or two words")
    p = sub.add_parser("remove", run=_cmd_change, help="they don't have it any more")
    p.add_argument("condition", help="as it is on the sheet")
    sub.add_parser("show", run=_cmd_show, help="the ones they have")
    return parser


def _cmd_change(player, args) -> None:
    player.modify_condition(args.action, args.condition)


def _cmd_show(player, _args) -> None:
    print(f"Conditions: {', '.join(player.conditions()) or 'none'}")
