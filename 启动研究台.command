#!/bin/zsh
cd -- "${0:A:h}" || exit 1
export PATH="/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS:$PATH"
exec python3 run.py serve --open
