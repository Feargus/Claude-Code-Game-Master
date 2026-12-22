#!/usr/bin/env python3
"""Plain dice: roll a notation and print the sum, with what each result means.

    dice.py "1d6" --for "Aurelio is home on 1-4"
    "1d20+5" a die plus a constant, "2d6" several dice of one size, "d6" one die,
    "2d6+1d4-1" dice of different sizes and constants, added or subtracted.

`--for` is required: what the results mean, said before the dice fall. It is
printed with the sum and written, with the game time, to the active campaign's
dice.log, so a roll can be checked against what was committed to.

Skill contests don't use this (skill_contest.py rolls its own dice). A world rule's
roll uses `roll` (rule_roll.py, gm-rule.sh roll); the GM rolls a one-off chance in
the story with `tools/gm-dice.sh` (a d6 with the odds set before the roll). Anything
it can't read in full is refused, never half-rolled.
"""

import random
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

LOG_FILE = "dice.log"

MAX_DICE = 100      # per term
MAX_SIDES = 1000

# One signed term: dice ("2d6", "d20") or a constant ("5").
_TERM = re.compile(r"([+-])(?:(\d*)d(\d+)|(\d+))")


class DiceError(ValueError):
    """A notation that can't be rolled. The message says what is allowed."""


def roll(notation: str, rng=random) -> int:
    """The sum of a roll of `notation`. `rng` is anything with randint(a, b), so
    tests can load the dice. Raises DiceError for a notation it can't read."""
    text = "".join(str(notation).lower().split())
    bad = DiceError(f"Can't read the dice '{notation}'. Use e.g. 1d20, 1d20+5, 2d6, d6 "
                    f"or 2d6+1d4-1.")
    if not text:
        raise bad
    if text[0] not in "+-":
        text = "+" + text

    total, position, dice_rolled = 0, 0, 0
    for term in _TERM.finditer(text):
        if term.start() != position:      # something between two terms wasn't read
            raise bad
        position = term.end()
        sign = 1 if term.group(1) == "+" else -1
        if term.group(4) is not None:     # a constant
            total += sign * int(term.group(4))
            continue
        count, sides = int(term.group(2) or 1), int(term.group(3))
        if not 1 <= count <= MAX_DICE:
            raise DiceError(f"Roll 1 to {MAX_DICE} dice at a time, not {count}.")
        if not 2 <= sides <= MAX_SIDES:
            raise DiceError(f"A die has 2 to {MAX_SIDES} sides, not {sides}.")
        total += sign * sum(rng.randint(1, sides) for _ in range(count))
        dice_rolled += count
    if position != len(text) or not dice_rolled:
        raise bad
    return total


def write_log(campaign_dir: Path, notation: str, total: int, meaning: str) -> None:
    """One line per roll in dice.log: when (real and game time), the dice, the sum
    and what the results meant."""
    from game_time import stored_time
    from json_ops import JsonOperations
    game = stored_time(JsonOperations(str(campaign_dir))) or "-"
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    with (campaign_dir / LOG_FILE).open("a", encoding="utf-8") as log:
        log.write(f"{stamp}\tgame {game}\t{notation} = {total}\tfor: {meaning}\n")


def build_parser():
    from cli_output import Parser
    parser = Parser(
        "gm-dice.sh", "Roll plain dice for a one-off chance in the story, and print the sum with what it means.",
        needs_campaign=False,
        notes="A chance the world has as a rule, read the same way every time: gm-rule.sh roll. "
              "Something someone does: gm-skill-contest.sh, never this.\n"
              'gm-dice.sh "1d6" --for "the frayed rope snaps on 1-2"')
    parser.add_argument("dice", help="1d20, 1d20+5, 2d6, d6, 2d6+1d4-1")
    parser.add_argument("--for", dest="meaning", metavar="what the results mean", required=True,
                        help='set before the roll: "Aurelio is home on 1-4", "hours = the roll"')
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    meaning = " ".join(args.meaning.split())
    if not meaning:
        print('[ERROR] Say what the results mean before the roll: --for "home on 1-4".',
              file=sys.stderr)
        return 1
    try:
        total = roll(args.dice)
    except DiceError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return 1
    from campaign_manager import CampaignManager
    campaign = CampaignManager().get_active_campaign_dir()
    if campaign is not None:
        write_log(Path(campaign), args.dice, total, meaning)
    print(f"{total} ({meaning})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
