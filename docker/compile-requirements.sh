#!/bin/sh
# Pin the newest versions of everything in the .in files. Run by `make requirements`.
set -e
pip install -q --user --disable-pip-version-check --root-user-action=ignore pip-tools
export PATH="$HOME/.local/bin:$PATH"
export CUSTOM_COMPILE_COMMAND="make requirements"
pip-compile -q --upgrade --strip-extras requirements.in
pip-compile -q --upgrade --strip-extras requirements-dev.in
