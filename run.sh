#!/bin/sh
# Fireline on Linux or macOS: makes its own environment the first time, then starts the duty desk.
#   ./run.sh            the desk on this machine, in the browser
#   ./run.sh --lan      also for the crews' phones on the same Wi-Fi or hotspot
set -e
cd "$(dirname "$0")"

PY=python3
command -v "$PY" >/dev/null 2>&1 || { echo "Python 3.11 or newer is needed (python3 was not found)."; exit 1; }

if [ ! -x .venv-run/bin/python ]; then
  echo "First run: making the environment in .venv-run and installing what Fireline needs. A few minutes."
  mkdir -p .venv-run
  touch .venv-run/.installing
fi
if [ -f .venv-run/.installing ]; then
  "$PY" -m venv .venv-run
  if ! .venv-run/bin/python -m pip install --timeout 60 --retries 4 --disable-pip-version-check -r requirements-run.txt; then
    echo "The install did not finish. Check the connection and run this again."
    exit 1
  fi
  rm .venv-run/.installing
fi

exec .venv-run/bin/python -m fireline "$@"
