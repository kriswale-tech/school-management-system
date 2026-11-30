#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat >&2 <<'EOF'
Usage: recreate.sh <dev|prod> <backend|celery-worker|celery-beat>

Recreates one application container with values from that stage's env file.
The current backend image tag is reused. Database and Redis are intentionally
excluded because recreating them can interrupt all application services.
EOF
}

stage="${1:-}"
service="${2:-}"

case "$stage" in
  dev|prod) ;;
  *) usage; exit 2 ;;
esac

case "$service" in
  backend|celery-worker|celery-beat) ;;
  *) usage; exit 2 ;;
esac

if [[ "$stage" == prod ]]; then
  read -r -p "Recreate production '$service'? Type 'prod' to continue: " confirmation
  if [[ "$confirmation" != prod ]]; then
    echo "Cancelled."
    exit 1
  fi
fi

stage_root="$HOME/school-management-system/$stage"
project_file="compose.$stage.yml"
backend_container="sms-${stage}-backend-1"

if [[ ! -f "$stage_root/compose.deploy.yml" || ! -f "$stage_root/$project_file" ]]; then
  echo "Compose files were not found under '$stage_root'. Has the $stage stack been deployed?" >&2
  exit 1
fi

if ! image_ref="$(docker inspect --format '{{.Config.Image}}' "$backend_container" 2>/dev/null)"; then
  echo "Container '$backend_container' was not found; cannot determine the deployed image tag." >&2
  exit 1
fi

if [[ "$image_ref" != *:* ]]; then
  echo "Could not read a tagged backend image from '$image_ref'." >&2
  exit 1
fi
export IMAGE_TAG="${image_ref##*:}"

cd "$stage_root"
docker compose -f compose.deploy.yml -f "$project_file" \
  up -d --no-deps --force-recreate "$service"
