"""The story begins (gm-session.sh begin): the character and whoever is with them come into the first
scene, once everything it needs is on record.

A new campaign is made with the ordinary commands, step by step (/new-game, /import): places, what
each faction is after, people, the main plot, the secrets, the opponent's clock; then the agents add
what they make of all that (`_by_agents`). As long as the character is nowhere, nobody is there to
learn anything, so a fact is known to nobody unless it says who knows it (world_ids.present). `begin`
comes last. It says all that is still missing, or it opens the campaign (`opened` in
campaign-overview.json): from then on the scene counts, news come, and factions act.
"""

from typing import Any

from cli_output import in_words


class BeginError(ValueError):
    """The story can't begin. Nothing was changed."""


def begun(json_ops) -> bool:
    """Whether the story has begun: before that a world is being made, with many records at once."""
    return bool((json_ops.load_json("campaign-overview.json") or {}).get("opened"))


def missing(json_ops) -> list[str]:
    """What the story still needs before it can begin, each with what to do about it; the place and the
    people of the first scene are `begin`'s own words."""
    return _by_the_gm(json_ops) or _by_agents(json_ops)


def _by_agents(json_ops, place: str = "<place>") -> list[str]:
    """What the agents haven't made yet who go by everything else: they are asked once all of that is on
    record, so this is missing only when nothing else is. `place`: where the story begins, so that
    nothing is laid at the character's feet there."""
    import cast
    import factions
    import facts
    import news
    import regard
    import weave
    from faction_decisions import ask
    out = []
    if judging := [factions.known(json_ops)[fid].get("name", fid) for fid in regard.unjudged(json_ops)]:
        out.append(f"how {in_words(judging)}, who know{'s' if len(judging) == 1 else ''} something of the character, "
                   f"regard{'s' if len(judging) == 1 else ''} them: {ask(judging)}")
    if cast.lacking(json_ops) and not any(cast.keeps(f) for f in facts.load(json_ops)):
        out.append(f'what the people keep to themselves, and what ties them: ask the agent `secret-keeper`, "{cast.MESSAGE}"')
    if not news.load(json_ops)["written"]:
        out.append(f'the news, and what carries it in this world: ask the agent `newsmonger`, "{news.MESSAGE}"')
    if weave.several(json_ops) and "woven" not in (json_ops.load_json("campaign-overview.json") or {}):
        out.append(f'what happens where the plots cross: ask the agent `plot-weaver`, "{weave.MESSAGE} The story begins at {place}."')
    return out


def _in_lines(lines: list[str]) -> list[str]:
    """What is missing, one to a line."""
    several = sum("ask the agent" in line for line in lines) > 1
    return [*(f"  - {line}" for line in lines), *(["  Ask all the agents in one message, and wait."] if several else [])]


def _by_the_gm(json_ops) -> list[str]:
    import faction_plan
    import factions
    from faction_decisions import ask
    from sheet import name
    out = []
    if not name(json_ops.load_json("character.json") or {}):
        out.append("the character: /create-character")
    if not (json_ops.load_json("campaign-overview.json") or {}).get("game_time"):
        out.append('when it starts: bash tools/gm-time.sh set "YYYY-MM-DD HH:MM"')
    if planless := [row.get("name", fid) for fid, row in factions.known(json_ops).items() if not faction_plan.own(json_ops, fid)]:
        out.append(f"what {in_words(planless)} {'is' if len(planless) == 1 else 'are'} after: {ask(planless)}")
    return out + _main_plot(json_ops)


def _main_plot(json_ops) -> list[str]:
    """What is missing of the main plot: the plot, the problem it begins with, the opponent's clock."""
    main = {key: plot for key, plot in (json_ops.load_json("plots.json") or {}).items()
            if plot.get("kind") == "main" and (plot.get("status") or "open") == "open"}
    if not main:
        return ["the main plot, the character's trouble: bash tools/gm-plot.sh plan (the skill `gm-plots`)"]
    out = [f'the problem that won\'t wait, where "{key}" stands now: bash tools/gm-plot.sh stands "{key}" "<...>"'
           for key, plot in main.items() if not plot.get("stands")]
    clocks = (json_ops.load_json("threat-clocks.json") or {}).values()
    if not any(set(clock.get("plots") or []) & set(main) and clock.get("current", 0) < clock.get("max", 1) for clock in clocks):
        out.append(f'the opponent\'s clock, which runs whatever the character does: bash tools/gm-clock.sh add "<name>" 4 --due-in 3d '
                   f'--text "<their aim>" --consequence "<what happens when it is full>" --plot "{next(iter(main))}"')
    return out


def not_yet(json_ops) -> list[str]:
    """What the brief of a campaign ends with whose story hasn't begun."""
    if begun(json_ops):
        return []
    lines = missing(json_ops)
    return ["", "[DO] The story hasn't begun yet" + (". Still missing:" if lines else "; everything is there."),
            *_in_lines(lines), '  Then: bash tools/gm-session.sh begin "<place>" "<who is there>"...']


def begin(session, place: str, names: list[str]) -> str:
    """Put the character at `place`, with the NPCs `names`, and open the campaign. Returns the place's
    key. Raises BeginError with everything that is missing, and then nothing was changed."""
    from scene_manager import SceneManager
    ops, scene = session.json_ops, SceneManager(session._wsd)
    if begun(ops):
        raise BeginError("The story has begun already. Another place: gm-session.sh move; somebody comes: gm-scene.sh enter.")
    lines, key = _by_the_gm(ops), ""
    try:
        key = session.check_destination(place)
        lines += _way_out(ops, key)
    except ValueError as error:
        lines.append(f"the place: {error}")
    lines += [f"who is there: {error}" for error in scene.unfit(names)]
    if lines := lines or _by_agents(ops, key):
        raise BeginError("\n".join(["The story can't begin yet. Still missing:", *_in_lines(lines)]))
    session.place_party(key)
    if names:
        scene.enter(names)
    overview = ops.load_json("campaign-overview.json")
    ops.save_json("campaign-overview.json", {**overview, "opened": overview["game_time"]})
    return key


def _way_out(json_ops, key: str) -> list[str]:
    """A place that no exit leads to or from, though there are others."""
    import sites
    places, site = json_ops.load_json("locations.json") or {}, sites.site_of(key)
    if places.get(site, {}).get("connections") or all(sites.site_of(p) == site for p in places):
        return []
    return [f'a way out of {site}: bash tools/gm-location.sh connect "{site}" "<a place on record>" "<how one gets there>"']


def _unset_relations(json_ops) -> list[str]:
    """Tied factions whose Relation was never written: unset it is 0, as if nothing were between them."""
    import faction_rules
    import factions
    names = factions.known(json_ops)
    return [f"[CHECK] {names.get(a, {}).get('name', a)} and {names.get(b, {}).get('name', b)} have a tie but no Relation: "
            f"bash tools/gm-rule.sh set \"Relation\" \"{a}+{b}\" N (−5 war to +5 allies)"
            for a, b in faction_rules.ties_without_relation(json_ops)]


def add_command(sub) -> None:
    p = sub.add_parser("begin", run=_cmd_begin, help="a new campaign's story begins, once everything is there", description=(
        "The story of a new campaign begins: the character comes into the first scene, with whoever is there. If "
        "something is still missing (the time, a faction's plan, the main plot, the opponent's clock, a described "
        "place with a way out, what the agents add last), nothing happens, and it says all that is missing. Until "
        "then nobody is there to learn anything: a fact is known to nobody unless it says who knows it."))
    p.add_argument("place", help="where it begins, on record and described")
    p.add_argument("names", nargs="*", metavar="npc", help="each who is there, besides the character")


def _cmd_begin(args) -> None:
    from cards import Cards
    from consequence_manager import ConsequenceManager, print_fired
    from loremaster import scene_lines
    from session_manager import SessionManager
    from time_manager import TimeManager, describe
    session = SessionManager()
    key, ops = begin(session, args.place, args.names), session.json_ops
    plots: dict[str, Any] = ops.load_json("plots.json")
    print("\n".join([f"[SUCCESS] The story begins at {key}: {describe(TimeManager().get_game_time())}",
                     *(f"  {name}: {plot['stands']}" for name, plot in plots.items() if plot.get("kind") == "main"),
                     "", *Cards(ops).scene(), *scene_lines(session.campaign_dir, key, arriving=True)]))
    print_fired(ConsequenceManager().tick_from_session()["fired"])
    for line in _unset_relations(ops):
        print(line)
