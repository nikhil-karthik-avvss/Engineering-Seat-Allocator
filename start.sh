#!/usr/bin/env bash
# Start the Engineering Seat Allocator for a demo.
#
#   ./start.sh                 start (seeds demo data on first run, keeps it afterwards)
#   ./start.sh --reset         wipe and re-seed the demo data, then start
#   ./start.sh [--reset] PHASE also jump to a phase: registration | ranklist | seatmatrix | choices | allotment | reallot
#
# Settings can go in a .env file (see .env.example). Default port: 8080.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"
RUN_DIR="$DIR/.run"
PID_FILE="$RUN_DIR/server.pid"
LOG_FILE="$RUN_DIR/server.log"
VENV="$DIR/esa_env"
PY="$VENV/bin/python"

RESET=0
PHASE=""
for arg in "$@"; do
  case "$arg" in
    --reset) RESET=1 ;;
    -h|--help) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) PHASE="$arg" ;;
  esac
done

if [[ -f .env ]]; then
  set -a; source .env; set +a
fi
PORT="${PORT:-8080}"

mkdir -p "$RUN_DIR"

if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "Already running (PID $(cat "$PID_FILE")) at http://localhost:$PORT/ - run ./stop.sh first."
  exit 1
fi

if (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then
  echo "Port $PORT is already in use by another program. Use another one, e.g.: PORT=8090 ./start.sh"
  exit 1
fi

# 1. Python environment
if [[ ! -x "$PY" ]]; then
  echo "==> Creating virtual environment (esa_env)"
  python3 -m venv "$VENV"
fi
if [[ ! -f "$RUN_DIR/requirements.stamp" ]] || ! cmp -s requirements.txt "$RUN_DIR/requirements.stamp"; then
  echo "==> Installing dependencies"
  "$PY" -m pip install -q --upgrade pip
  "$PY" -m pip install -q --resume-retries 5 -r requirements.txt 2>/dev/null || "$PY" -m pip install -q -r requirements.txt
  cp requirements.txt "$RUN_DIR/requirements.stamp"
fi

# 2. Database
echo "==> Applying migrations"
"$PY" manage.py migrate --noinput -v0

HAS_DATA=$("$PY" manage.py shell -v0 -c "from pages.models import Set; print(int(Set.objects.exists()))")
if [[ "$RESET" == 1 || "$HAS_DATA" == 0 ]]; then
  echo "==> Seeding demo data"
  "$PY" manage.py seed_demo
fi

if [[ -n "$PHASE" ]]; then
  echo "==> Moving to phase: $PHASE"
  "$PY" manage.py demo_phase "$PHASE"
fi

# 3. Server
echo "==> Starting server on port $PORT"
nohup "$PY" "$DIR/manage.py" runserver "127.0.0.1:$PORT" --noreload >"$LOG_FILE" 2>&1 &
echo $! >"$PID_FILE"

for _ in $(seq 1 40); do
  if (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then break; fi
  if ! kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    echo "Server failed to start. Log ($LOG_FILE):"; tail -20 "$LOG_FILE"; rm -f "$PID_FILE"; exit 1
  fi
  sleep 0.25
done

PRESENTER=$("$PY" manage.py shell -v0 -c "from pages.models import Student; s=Student.objects.order_by('Student_ID').first(); print(f'{s.Student_ID}  ({s.Name})' if s else '-')")
TOPPER=$("$PY" manage.py shell -v0 -c "from pages.models import Student; s=Student.objects.filter(Allow_Login=1).order_by('-Cut_Off_Marks').first(); print(s.Student_ID if s else '-')")
BLOCKED=$("$PY" manage.py shell -v0 -c "from pages.models import Student; s=Student.objects.filter(Allow_Login=0).first(); print(s.Student_ID if s else '-')")
CURRENT=$("$PY" manage.py demo_phase)

cat <<EOF

  Engineering Seat Allocator is running   (PID $(cat "$PID_FILE"))

  App            http://localhost:$PORT/
  Django admin   http://localhost:$PORT/admin/        admin / admin123
  $CURRENT

  Student login (password: student123)
    Presenter     $PRESENTER  - choices not filled yet, fill them live
    Top ranker    $TOPPER
    Blocked       $BLOCKED  - documents failed verification
  College login   IDs 1-8, password: college123
  Live registration documents: demo_docs/  (see demo_docs/README.txt)

  Change phase:  ./phase.sh next   |   ./phase.sh <name>
  Logs:          tail -f .run/server.log
  Stop:          ./stop.sh

EOF

if [[ "${NO_BROWSER:-0}" != 1 ]] && command -v xdg-open >/dev/null; then
  xdg-open "http://localhost:$PORT/" >/dev/null 2>&1 || true
fi
