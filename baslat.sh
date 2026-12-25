#!/usr/bin/env sh
# GAMM'ı başlatır. İlk açılışta kendi sanal ortamını kurar.
set -e
cd "$(dirname "$0")"
PY=.venv/bin/python
if [ ! -f .venv/kuruldu-2 ]; then
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || { echo "Python 3.11 ya da yenisi gerekli."; exit 1; }
  python3 -m venv .venv
  $PY -m pip install -q --disable-pip-version-check -e ".[ses,pc,hesap]" || $PY -m pip install -q --disable-pip-version-check -e .
  touch .venv/kuruldu-2
fi
exec $PY -m gamm "$@"
