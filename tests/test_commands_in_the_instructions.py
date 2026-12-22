"""Every tool command written in the GM's instructions exists: the tool, the command and each
option, as the tool itself knows them (its parser: lib/cli_output.py)."""

import re

import pytest

from tests.test_help import NOT_A_TOOL, ROOT, TOOLS, parser_of

CLAUDE = ROOT / ".claude"
INSTRUCTIONS = sorted(p.relative_to(ROOT) for p in (
    ROOT / "CLAUDE.md", *CLAUDE.glob("skills/**/*.md"), *CLAUDE.glob("commands/*.md"),
    *CLAUDE.glob("agents/*.md"), *CLAUDE.glob("workflows/*.md")))
CODE = re.compile(r"```(.*?)```|`([^`\n]+)`", re.S)
CALL = re.compile(r"(gm-[a-z-]+\.sh)((?:(?!gm-[a-z-]+\.sh|<<'EOF'|\n|&&|;|#).)*)")


def calls(text: str) -> list[tuple[str, str]]:
    """[(tool, the words after it)] in the text's code; one over several lines is one call."""
    found = []
    for block, span in CODE.findall(text):
        found += CALL.findall((block or span).replace("\\\n", " ").replace("\\|", "|"))
    return found


def wrong_with(tool: str, words: str) -> str:
    """What the tool wouldn't understand of a call as written, or ''."""
    if tool in NOT_A_TOOL or words.startswith("  "):              # a list: "gm-npc.sh    NPC sheets"
        return ""
    if tool not in TOOLS:
        return "no such tool"
    parser = parser_of(tool)
    commands, parsers = parser._commands(), [parser]
    if commands and words.startswith(" "):
        named = re.match(r" ([a-z][a-z-]*(?:\|[a-z][a-z-]*)*)(?![\w=])", words)
        if named:
            names = named.group(1).split("|")
            if unknown := [name for name in names if name not in commands]:
                return f"no command {', '.join(unknown)}"
            parsers = [commands[name] for name in names]
        elif words[1:2] in ("-", "<", "…", "["):                  # an option, or "<command>"
            parsers += commands.values()
        elif tool == "gm-note.sh":                                # the word add may be left out
            if re.match(r' "[^"]*" "', words):
                return "two texts for one fact"
            parsers = [commands["add"]]
        else:
            return "no command"
    known = {option for p in parsers for action in p._actions for option in action.option_strings}
    unquoted = re.sub(r'"[^"]*"|\'[^\']*\'', "", words)
    unknown = [o for o in re.findall(r"(?<![\w-])--[a-z][a-z-]*", unquoted) if o not in known]
    return f"no option {', '.join(unknown)}" if unknown else ""


@pytest.mark.parametrize("path", INSTRUCTIONS, ids=str)
def test_every_command_in_the_instructions_exists(path):
    text = (ROOT / path).read_text(encoding="utf-8")
    wrong = [f"{tool}{words.rstrip()}: {why}" for tool, words in calls(text) if (why := wrong_with(tool, words))]
    assert not wrong, "\n".join(wrong)


def test_the_check_finds_what_is_wrong():
    text = ("`bash tools/gm-note.sh \"Wren left\" --holders npc:Wren` and `gm-plot.sh complete|fail \"X\" \"Y\"`\n"
            "| a \\| b | `gm-clock.sh ad \"X\" 3` |\n```bash\nbash tools/gm-npc.sh create \"Wren\" \\\n"
            "    --alais W\n./tools/gm-consequence.sh \"[event]\" \"[timing]\"\nbash tools/gm-memory.sh list\n"
            "bash tools/gm-note.sh \"lore\" \"The moon is a ship\"\n```\n")
    assert [wrong_with(*call) for call in calls(text)] == [
        "", "", "no command ad", "no option --alais", "no command", "no such tool", "two texts for one fact"]
