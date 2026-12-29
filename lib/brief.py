"""The session brief: what the GM reads at the start of a session.

`gm-session.sh context` prints it (SessionManager.get_full_context hands over to
`Brief.text`). It reads the campaign's files and writes nothing.
"""


from typing import Any

import facts as fact_file
from consequence_manager import fact_trigger, sentence, then_line
from entity_manager import is_party_member
from note_manager import fact_text
from threat_clocks import clock_lines


class Brief:
    """The brief for one campaign, built from a SessionManager's view of it."""

    # The sections in the order they are printed: each is a method
    # `_section_<name>` returning its lines ([] when it has nothing to show).
    # A fight that is on comes first, and a run through a computer system. Then by plot: each open plot with its clocks, the
    # consequences waiting in it and what the character doesn't know of it; then
    # what belongs to no plot; the character; the world; the scene; then the
    # newest facts not shown above, so the cards don't repeat them.
    SECTIONS = ("header", "fight", "run", "plots", "main_plot", "unplotted",
                "character", "party", "wrong_beliefs", "world", "world_rules", "faction_turns", "cast", "weave", "news",
                "voice", "scene", "latest")
    SECRETS_PER_PLOT = 5     # what the character doesn't know, newest first
    LATEST = 5               # the newest facts not shown above
    SEEN_THROUGH = 3         # what the character believed and knows better by now

    def __init__(self, session):
        self.session = session
        self.json_ops = session.json_ops
        self.campaign_dir = session.campaign_dir
        self.campaign_file = session.campaign_file
        self.character_file = session.character_file
        self._wsd = session._wsd

    def text(self) -> str:
        return self.get_full_context()

    def get_full_context(self) -> str:
        """The whole brief: each section in turn. Some sections leave what they
        loaded or showed for later ones (the location, the character, the facts
        already printed)."""
        self.shown_texts = []       # facts printed so far, so the cards don't repeat them
        self.shown_ids = set()
        lines = []
        for section in self.SECTIONS:
            lines += getattr(self, f"_section_{section}")()
        return "\n".join(lines)

    def _section_header(self) -> list[str]:
        lines = []

        # --- Campaign header ---
        from game_time import current_time
        from time_manager import describe
        campaign = self.json_ops.load_json(self.campaign_file) or {}
        world = self.json_ops.load_json("world-bible.json") or {}
        campaign_name = world.get('name') or campaign.get('campaign_name') or 'Unknown Campaign'
        location = campaign.get('player_position', {}).get('current_location', 'Unknown')
        now = current_time(self.json_ops)

        lines.append("=== SESSION CONTEXT ===")
        lines.append(f"Campaign: {campaign_name}")
        lines.append(f"Location: {location} | Time: "
                     + (describe(now) if now else 'not set yet (gm-time.sh set "YYYY-MM-DD HH:MM")'))
        import packages
        lines += packages.do_line(self.campaign_dir)
        self.campaign = campaign
        self.location = location
        return lines

    def _section_fight(self) -> list[str]:
        """The fight that is on, if one is: play goes on in the middle of it."""
        from combat_manager import ADD_ENEMY, CombatManager
        fight = CombatManager(self._wsd)
        if not fight.running():
            return []
        return ["", "--- A FIGHT IS ON (load gm-combat and go on in the middle of it) ---",
                *(fight.fighter_lines() or [f"  no enemies yet: {ADD_ENEMY}"])]

    def _section_run(self) -> list[str]:
        """The run through a computer system that is on, if one is (net_run.py)."""
        import net_run
        lines = net_run.for_the_brief(self.json_ops)
        return ["", *lines] if lines else []

    def _section_voice(self) -> list[str]:
        lines = []
        # --- Narrative Voice (write the prose in the world's authorial voice) ---
        bible = self.json_ops.load_json("world-bible.json") or {}
        voice = bible.get("voice") or {}
        narration = str(voice.get("narration") or "").strip()
        style = (voice.get("style") or "").strip()
        passages = [str(p).strip() for p in (voice.get("sample_passages") or []) if str(p).strip()]
        from glossary import terms as glossary_terms
        words = glossary_terms(self.json_ops)
        if narration or style or passages or words:
            lines.append("")
            lines.append("--- NARRATIVE VOICE (narrate in this voice; a prose target, NOT lore) ---")
            if narration:
                lines.append(f"Narration: {narration}, in every reply (the samples give the "
                             "voice, not the person or tense)")
            if style:
                lines.append(f"Style: {style}")
            if words:
                lines.append("The world's own words (what one means: gm-glossary.sh show "
                             "\"<term>\"): " + ", ".join(words))
            for p in passages[:3]:
                lines.append(f"  | {p}")
        return lines

    def _section_world(self) -> list[str]:
        """What the world is, as the player approved it (the bible's premise, genre bend,
        tone and themes): it keeps what is invented in play the world's own."""
        from world_bible import world_lines
        lines = world_lines(self.json_ops.load_json("world-bible.json") or {})
        return ["", "--- THE WORLD (what you invent fits it: people, places, events) ---",
                *lines] if lines else []

    def _sketches(self, plot: dict[str, Any]) -> list[str]:
        """The plot's people and places that are only named: a person with no look or personality, a place
        with no description."""
        npcs, places = self.json_ops.load_json("npcs.json") or {}, self.json_ops.load_json("locations.json") or {}
        out = []
        for kind, _, key in (cid.partition(":") for cid in plot.get("involves") or []):
            npc = npcs.get(key, {})
            if (kind == "npc" and not (npc.get("look") or npc.get("personality"))) or \
                    (kind == "location" and not str(places.get(key, {}).get("description") or "").strip()):
                out.append(key)
        return out

    def _section_plots(self) -> list[str]:
        """Every open plot, most pressing first (plot_manager.plot_order): where it
        stands, whose goal it is, who and what in it is still a sketch, its
        clocks, the consequences waiting in it, and what the character doesn't
        know of it (secrets and facts only others hold), newest first."""
        from plot_manager import plot_name, plot_order
        plots = self.json_ops.load_json("plots.json") or {}
        self.open_plots = keys = plot_order(self.json_ops, plots)
        if not keys:
            return []
        lines = ["", "--- PLOTS (most pressing first; gm-plot.sh show \"<plot>\" for one in full) ---"]
        for key in keys:
            p = plots[key]
            lines.append(f"{plot_name(self.json_ops, key, p)}: {p.get('stands') or p.get('goal', '')}")
            if p.get("stands") and p.get("goal"):
                lines.append(f"  goal: {p['goal']}")
            if sketches := self._sketches(p):
                lines.append(f"  still sketches (named, not built): {', '.join(sketches)}")
            lines += self._belongings(lambda plots_of, k=key: k in plots_of,
                                      f'gm-note.sh find --plot "{key}" --hidden')
        import antagonist
        return lines + antagonist.next_step(self.json_ops)

    def _section_unplotted(self) -> list[str]:
        """Clocks, waiting consequences and what the character doesn't know that
        belong to no open plot."""
        open_plots = set(getattr(self, "open_plots", []))
        body = self._belongings(lambda plots_of: not open_plots & set(plots_of),
                                "gm-note.sh find --hidden", unplotted=True)
        return ["", "--- IN NO PLOT ---"] + body if body else []

    def _steps(self, clocks: dict) -> dict[str, str]:
        """{clock: "Hessa Tolland by 18:00, Thursday, 18 June 2189"} for the steps people take
        for their aims (aims.py): they come by themselves, so a word each is enough."""
        import aims
        out = {}
        for who, aim in aims.current(fact_file.load(self.json_ops)).items():
            for coming in aims.steps(self.json_ops, aim):
                if coming["clock"] in clocks:
                    out[coming["clock"]] = f"{who.partition(':')[2]} by {coming['by']}"
        return out

    def _belongings(self, belongs, more_hint: str, unplotted: bool = False) -> list[str]:
        """The lines under one plot: its clocks, the consequences waiting for a
        recorded fact, and what the character doesn't know of it: what fits the scene first,
        and last what only the dead knew, which can still come out (a letter, their room).
        `belongs(plots)` says whether a record with that `plots` list is in it."""
        lines = []
        clocks = {n: c for n, c in (self.json_ops.load_json("threat-clocks.json") or {}).items()
                  if isinstance(c, dict) and belongs(c.get("plots") or [])}
        steps = self._steps(clocks) if unplotted else {}
        lines += clock_lines({n: c for n, c in clocks.items() if n not in steps},
                             self.json_ops.load_json("consequences.json") or {})
        if steps:
            lines.append(f"  people's next steps (gm-npc.sh aim): {'; '.join(steps.values())}")
        # Only those a recorded fact triggers, which the GM must recognise: the
        # scripts fire the others themselves and print them then; one that fired
        # and isn't resolved comes back each time time passes (time_manager.py).
        for c in self._open_consequences():
            if not belongs(c.get("plots") or []) or c.get("fired"):
                continue
            if fact_trigger(c):
                lines += [f"  {c['id']} waits for: {sentence(fact_trigger(c))}",
                          then_line(c)]
        unknown = self._scene().rank([f for f in self._facts_newest_first()
                                      if self._unknown_to_character(f)
                                      and belongs(f.get("plots") or [])])
        unknown.sort(key=lambda f: bool(f["holders"]) and not self._living(f["holders"]))
        if unknown:
            lines.append(f"  {self._character_name()} doesn't know:")
            for f in unknown[:self.SECRETS_PER_PLOT]:
                lines.append(f"    {self._fact_line(f)}")
            if len(unknown) > self.SECRETS_PER_PLOT:
                lines.append(f"    + {len(unknown) - self.SECRETS_PER_PLOT} more: {more_hint}")
        return lines

    def _section_latest(self) -> list[str]:
        """What just happened, for picking up where play stopped: the newest facts
        not printed above, unless all are from before the story began. The newer ones that
        were are named by id first, so the order stays readable."""
        opened = str((self.json_ops.load_json(self.campaign_file) or {}).get("opened") or "")
        facts = [f for f in self._facts_newest_first() if not fact_file.is_state(f)]
        facts = [f for f in facts if str(f.get("game_time") or "") > opened] or facts
        fresh = [f for f in facts if f.get("id") not in self.shown_ids][:self.LATEST]
        if not fresh:
            return []
        newer = [f["id"] for f in facts if f.get("id") in self.shown_ids
                 and self._number(f) > self._number(fresh[0])]
        from note_manager import NARROW
        lines = ["", "--- LATEST (the newest facts not shown above) ---"]
        if newer:
            lines.append(f"  newer, above: {', '.join(newer)}")
        lines += [f"  {self._fact_line(f)}" for f in fresh]
        return lines + [f"  more: {NARROW}"]

    # ---------- what the plot sections read ----------

    def _facts_newest_first(self) -> list[dict]:
        """The facts the GM may read; what is sealed the cards name, where it may come out."""
        return fact_file.newest_first([f for f in fact_file.load(self.json_ops) if not f.get("sealed")])

    _number = staticmethod(fact_file.number)

    @staticmethod
    def _unknown_to_character(f: dict) -> bool:
        """A secret, or a fact only others hold; attitudes and aims are on the cards, and the
        character's wrong beliefs have their own section."""
        holders = f.get("holders")
        return (isinstance(holders, list) and not {"player", "public"} & set(holders)
                and not fact_file.is_state(f))

    def _living(self, holders: list[str]) -> list[str]:
        """The holders who are alive; a faction, the street and everyone always are."""
        from entity_manager import is_dead
        npcs = self.json_ops.load_json("npcs.json") or {}
        return [h for h in holders if not (h.startswith("npc:") and is_dead(npcs.get(h[4:]) or {}))]

    def _fact_line(self, f: dict) -> str:
        """`fN <text>` with who knows it when only others do (of the living, if one is); marks
        it printed."""
        self.shown_ids.add(f.get("id"))
        self.shown_texts.append(f.get("fact", ""))
        text = fact_text(f, self._character_name()).replace("[HIDDEN FROM PLAYER] ", "")
        holders = f.get("holders")
        if self._unknown_to_character(f) and holders:
            from world_rules import holder_name
            living = self._living(holders)
            names = [holder_name(self.json_ops, h) for h in living or holders]
            verb = ("knows" if len(names) == 1 else "know") if living else "knew, dead"
            text += f" ({', '.join(names)} {verb})"
        return f"{f.get('id')} {text}"

    def _scene(self):
        """The scene's ranking (recall.SceneRanker): the current place and the people
        in the scene. Those that fit best come first."""
        if getattr(self, "_scene_ranker", None) is None:
            from entity_manager import npcs_present
            from recall import SceneRanker
            overview = self.json_ops.load_json(self.campaign_file) or {}
            pos = overview.get("player_position") or {}
            location = pos.get("current_location", "") if isinstance(pos, dict) else ""
            npcs = self.json_ops.load_json("npcs.json") or {}
            self._scene_ranker = SceneRanker(self.json_ops, location,
                                             npcs_present(npcs, location, overview.get("scene")))
        return self._scene_ranker

    def _character_name(self) -> str:
        import sheet as sheet_mod
        return sheet_mod.name(self.json_ops.load_json("character.json") or {}) or "The character"

    def _open_consequences(self) -> list[dict]:
        return (self.json_ops.load_json("consequences.json") or {}).get("active") or []

    def _section_wrong_beliefs(self) -> list[str]:
        """What the character holds that is wrong or partial; apart from it, what they have
        seen through since, as far as it fits the scene. That stays listed: a version can be
        wrong in something its truth doesn't mention."""
        lines = []
        name = ((self.json_ops.load_json("character.json") or {}).get("identity") or {}).get(
            "name") or "The player character"
        still, seen_through = self._wrong_beliefs()
        for head, rows in ((f"WHAT {name.upper()} GETS WRONG (narrate from the belief; the truth is for you)",
                            still),
                           (f"WHAT {name.upper()} HAS SEEN THROUGH (knows the truth by now: only what it "
                            f"leaves open can still mislead)", seen_through)):
            if rows:
                lines += ["", f"--- {head} ---", *(f"- {row}" for row in rows)]
        return lines

    def _section_character(self) -> list[str]:
        lines = []
        # --- Character ---
        lines.append("")
        lines.append("--- CHARACTER ---")
        # A damaged character.json stops the brief (JsonFileError), like any other
        # file: "No character found" would send the GM off to create a new one.
        char = self.json_ops.load_json("character.json") or None

        if char:
            import sheet as sheet_mod
            from body import summary as wound_summary
            from growth import growth_due, level, next_level_xp, xp_total
            from world_bible import currency
            identity = char.get('identity') or {}
            who = " ".join(x for x in (identity.get('race'), identity.get('role')) if x)
            import conditions
            has = conditions.line(self.json_ops, char)
            lines.append(f"{sheet_mod.name(char)}" + (f" ({who})" if who else "")
                         + f" - Level {level(char)} | Wounds: {wound_summary(char)}"
                         f" | XP: {xp_total(char)}/{next_level_xp(char)}"
                         f" | {currency(self.json_ops).capitalize()}: "
                         f"{sheet_mod.get(char, 'possessions', 'credits', 0)}")
            if has:
                lines.append(f"Conditions: {has}")
            # The whole sheet, as gm-player.sh show has it: traits, perks, luck, the
            # gear and the inventory in full (concealed gear marked), armor and
            # cyberware; not what the line above says, nor the skills' practice.
            import factions
            from body import details
            names = {fid: row.get("name", fid) for fid, row in factions.known(self.json_ops).items()}
            lines += sheet_mod.describe(char, names, skip=(
                "progress", "possessions.credits", "status.state", "status.conditions"))
            lines += details(char)
            import frames
            lines += frames.called(self.json_ops, *sheet_mod.get(char, "possessions", "vehicles", []))
            due = growth_due(char)
            if due:
                lines.append(f"Growth due: {due} level{'s' if due != 1 else ''}, at the next quiet "
                             f"moment (rest, sleep, time alone): load gm-growth then. "
                             f"Never mention it to the player before.")
        else:
            lines.append("No character found.")
        self.char = char
        return lines

    def _section_party(self) -> list[str]:
        lines = []
        # --- Party Members ---
        npcs = self.json_ops.load_json("npcs.json") or {}
        party = [n for n, d in npcs.items() if isinstance(d, dict) and is_party_member(d)]
        self.npcs = npcs
        if not party:
            return lines
        lines.append("")
        lines.append(f"--- PARTY MEMBERS (with {self._character_name()} wherever they go) ---")
        from body import hurt
        lines.append(", ".join(name + (f" ({hurt(npcs[name])})" if hurt(npcs[name]) else "") for name in party))
        return lines

    def _section_scene(self) -> list[str]:
        """The scene as cards (lib/cards.py): the place, then everyone present.
        Facts printed in an earlier section are named by id. The place's plots
        are in PLOTS above."""
        from cards import Cards
        cards = Cards(self.json_ops, shown_ids=self.shown_ids, shown_texts=self.shown_texts)
        lines = cards.scene(plots=False)
        self.shown_ids |= cards.shown                  # LATEST leaves out what the cards printed
        if note := self.session.paused():
            lines = [f"Where play stopped last time: {note}", *lines]
        return (["", "--- THE SCENE (play the people as their cards say; they know only "
                     f"what is on their card or shared with {self._character_name()}) ---"]
                + lines)

    def _section_world_rules(self) -> list[str]:
        """The campaign's own rules (world_rules.py), their texts never cut: the GM is
        told to follow them exactly."""
        import world_rules
        rules = world_rules.brief_lines(self.json_ops)
        if not rules:
            return []
        return ["", "--- YOUR WORLD'S RULES (follow exactly) ---"] + rules

    def _section_faction_turns(self) -> list[str]:
        """What the faction bag has drawn and nobody has played yet."""
        import faction_rules
        owed = faction_rules.owed_lines(self.json_ops) + faction_rules.offer_lines(self.json_ops)
        return ["", *owed] if owed else []

    def _section_cast(self) -> list[str]:
        """Who has come into the story and has nothing of their own yet (cast.py): asked for when
        a session ends, and here if that was forgotten."""
        import cast
        lines = cast.do_line(self.json_ops, "Before the first scene")
        return ["", *lines] if lines else []

    def _section_main_plot(self) -> list[str]:
        """The character has no main plot (plot_manager.py)."""
        from plot_manager import without_main
        lines = without_main(self.json_ops)
        return ["", *lines] if lines else []

    def _section_weave(self) -> list[str]:
        """The plots have moved since they were last woven together (weave.py): asked for when a
        session ends, and here if that was forgotten."""
        import weave
        lines = weave.do_line(self.json_ops)
        return ["", *lines] if lines else []

    def _section_news(self) -> list[str]:
        """A new day's news that nobody has written yet (news.py)."""
        import news
        lines = news.do_line(self.json_ops)
        return ["", *lines] if lines else []

    # ==================== Private Helpers ====================

    def _wrong_beliefs(self):
        """(what the player character holds that is wrong or partial, what of it they have
        seen through since), each line with the truth beside it, so the GM narrates from
        the belief; a truth printed above is named by its id. What they have seen through:
        those that fit the scene best, the rest by id."""
        entries = fact_file.load(self.json_ops)
        by_id = {f.get('id'): f for f in entries}
        out, known_better = [], []
        held = [f for f in entries if 'player' in (f.get('holders') or [])
                and f.get('truth') in ('wrong', 'partial')]
        seen = [f for f in held if fact_file.seen_through(f, entries, ["player"])]
        fit = self._scene().rank(seen) if len(seen) > self.SEEN_THROUGH else seen
        rest = {f.get('id') for f in fit[self.SEEN_THROUGH:]}
        for f in held:
            if f.get('id') in rest:
                continue
            better = f in seen
            kind = "" if better else " (believes)" if f['truth'] == 'wrong' else " (knows only part)"
            line = f"{f.get('id')}{kind}: {f.get('fact', '')}"
            true = by_id.get(f.get('version_of'))
            shown = getattr(self, "shown_ids", set())
            if true and true.get('id') in shown:
                line += f"  → truth: {true.get('id')} (above)"
            elif true:
                line += f"  → truth, {true.get('id')}: {fact_file.shown(true)}"
                shown.add(true.get('id'))
            shown.add(f.get('id'))
            self.shown_ids = shown
            (known_better if better else out).append(line)
            self.shown_texts = getattr(self, "shown_texts", []) + [f.get('fact', '')]
        if rest:
            known_better.append(f"+{len(rest)} more: gm-note.sh show "
                                + " ".join(f.get('id') for f in seen if f.get('id') in rest))
        return out, known_better
