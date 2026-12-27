"""Starts a tool: `python lib/tool.py <module> <word>...`, which is all that the wrappers in tools/
do (tools/common.sh). The module defines the tool's commands (`build_parser`, cli_output.Parser).

The modules import each other by name: Python looks for them in this folder, because this script
lies in it, and so does pytest (`pythonpath` in pyproject.toml).
"""

import importlib
import sys

if __name__ == "__main__":
    sys.exit(importlib.import_module(sys.argv.pop(1)).build_parser().run())
