#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat >&2 <<'EOF'
Usage: logs.sh <dev|prod> <backend|db|redis|celery-worker|celery-beat>

Shows the last 100 log lines and follows new output. Set TAIL_LINES to change
the number of initial lines, for example: TAIL_LINES=250 ./logs.sh dev backend
EOF
}

stage="${1:-}"
service="${2:-}"

case "$stage" in
  dev|prod) ;;
  *) usage; exit 2 ;;
esac

case "$service" in
  backend|db|redis|celery-worker|celery-beat) ;;
  *) usage; exit 2 ;;
esac

tail_lines="${TAIL_LINES:-100}"
if [[ ! "$tail_lines" =~ ^[0-9]+$ ]]; then
  echo "TAIL_LINES must be a whole number." >&2
  exit 2
fi

container="sms-${stage}-${service}-1"
if ! docker inspect "$container" >/dev/null 2>&1; then
  echo "Container '$container' was not found. Has the $stage stack been deployed?" >&2
  exit 1
fi

exec docker logs --tail "$tail_lines" --follow "$container"
