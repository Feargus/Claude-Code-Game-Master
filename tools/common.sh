#!/bin/bash
# common.sh: what every tool in this folder loads first. A tool passes the words it is given
# on to its Python in lib/ and does nothing else: the words, their help and their mistakes,
# the active campaign and the commands' turns are lib/cli_output.py's (Parser).
# See docs/conventions/tool-wrapper-contract.md.

# The managers look for world-state/ in the working directory: go to the project's folder,
# wherever the command was typed. CALLER_PWD keeps that place, for a path given relative to it.
export CALLER_PWD="$PWD"
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1

# uv runs the Python that has the project's packages.
if command -v uv >/dev/null 2>&1; then
    PYTHON_CMD="uv run python"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON_CMD="python3"
elif command -v python >/dev/null 2>&1; then
    PYTHON_CMD="python"
else
    echo "[ERROR] No Python interpreter found: install Python 3.11+." >&2
    exit 1
fi

# run_tool <module>.py "$@": the Python behind a tool, with the words as they came
run_tool() {
    $PYTHON_CMD "lib/$1" "${@:2}"
}
