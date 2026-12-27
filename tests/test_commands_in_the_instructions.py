"""Every tool command written in the GM's instructions exists, and every one that the tools print:
the tool, the command and each option, as the tool itself knows them (its parser: lib/cli_output.py)."""

import ast
import re

import pytest

from tests.test_help import ROOT, TOOLS, parser_of

CLAUDE = ROOT / ".claude"
INSTRUCTIONS = sorted(p.relative_to(ROOT) for p in (
    ROOT / "CLAUDE.md", *CLAUDE.glob("skills/**/*.md"), *CLAUDE.glob("commands/*.md"),
    *CLAUDE.glob("agents/*.md")))
CODE = re.compile(r"```(.*?)```|`([^`\n]+)`", re.S)
CALL = re.compile(r"(gm-[a-z-]+\.sh)((?:(?!gm-[a-z-]+\.sh|<<'EOF'|\n|&&|;|#).)*)")

# Outside of code: up to a bracket, a comma or the end of the sentence.
PRINTED = re.compile(r"""tools/(gm-[a-z-]+\.sh)((?: (?:"[^"\n]*"|[^`;,()\n". ]|\.(?! ))+)*)""")


def calls(text: str) -> list[tuple[str, str]]:
    """[(tool, the words after it)] in the text's code; one over several lines is one call."""
    found = []
    for block, span in CODE.findall(text):
        found += CALL.findall((block or span).replace("\\\n", " ").replace("\\|", "|"))
    return found


def wrong_with(tool: str, words: str) -> str:
    """What the tool wouldn't understand of a call as written, or ''."""
    if words.startswith("  "):                                   # a list: "gm-npc.sh    NPC sheets"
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


def said(source: str) -> list[str]:
    """The texts in a module that it can print: every string but the docstrings, with X for what is
    filled in."""
    tree = ast.parse(source)
    skip = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
    skip |= {id(part) for node in ast.walk(tree) if isinstance(node, ast.JoinedStr) for part in ast.walk(node) if part is not node}
    texts = []
    for node in ast.walk(tree):
        if id(node) not in skip and isinstance(node, ast.JoinedStr):
            texts.append("".join(part.value if isinstance(part, ast.Constant) else "X" for part in node.values))
        elif id(node) not in skip and isinstance(node, ast.Constant) and isinstance(node.value, str):
            texts.append(node.value)
    return texts


@pytest.mark.parametrize("path", sorted((ROOT / "lib").glob("*.py")), ids=lambda p: p.stem)
def test_every_command_the_tools_print_exists(path):
    """What a command prints ends with the next command, ready to run (docs/conventions/output.md)."""
    wrong = [f"{tool}{words}: {why}" for text in said(path.read_text(encoding="utf-8"))
             for tool, words in PRINTED.findall(text)
             if (why := wrong_with(tool, words)) not in ("", "no command")]
    assert not wrong, "\n".join(wrong)


def test_the_check_finds_what_is_wrong():
    text = ("`bash tools/gm-note.sh \"Wren left\" --holders npc:Wren` and `gm-plot.sh complete|fail \"X\" \"Y\"`\n"
            "| a \\| b | `gm-clock.sh ad \"X\" 3` |\n```bash\nbash tools/gm-npc.sh create \"Wren\" \\\n"
            "    --alais W\n./tools/gm-consequence.sh \"[event]\" \"[timing]\"\nbash tools/gm-memory.sh list\n"
            "bash tools/gm-note.sh \"lore\" \"The moon is a ship\"\n```\n")
    assert [wrong_with(*call) for call in calls(text)] == [
        "", "", "no command ad", "no option --alais", "no command", "no such tool", "two texts for one fact"]
