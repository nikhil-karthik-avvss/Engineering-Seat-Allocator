#!/usr/bin/env bash
# Show or change the counselling phase (the same switches the admin flips in /admin/pages/set/).
#
#   ./phase.sh           show the current phase
#   ./phase.sh next      advance one phase
#   ./phase.sh NAME      registration | ranklist | seatmatrix | choices | allotment | reallot
#
# Moving to "reallot" fills in round-1 responses for students who haven't responded
# (the presenter's own response is kept). Works while the server is running.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"
if [[ -f .env ]]; then
  set -a; source .env; set +a
fi
exec "$DIR/esa_env/bin/python" manage.py demo_phase "$@"
