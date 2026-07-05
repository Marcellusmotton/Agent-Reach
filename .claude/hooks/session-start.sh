#!/bin/bash
set -euo pipefail

if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ]; then
  exit 0
fi

cd "$CLAUDE_PROJECT_DIR"

# System pip/setuptools on this image can't build sdist-only deps
# (e.g. sgmllib3k hits distutils' missing install_layout attr).
python3 -m pip install --user --upgrade pip setuptools wheel

python3 -m pip install -e ".[dev]"
