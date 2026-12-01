#!/bin/sh
set -eu

# Render launches this file through /bin/sh; keep quoting inside the script.
cd -- "$(dirname -- "$0")"
export PGOPTIONS='-c lock_timeout=5000 -c statement_timeout=60000'

# Replace the shell so Flask's exit status reaches Render unchanged.
exec flask --app run.py db upgrade
