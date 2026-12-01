#!/usr/bin/env bash
# Create a Django superuser on the dev or prod VPS.
# Run this from a checkout of the repo, on the VPS:
#
#   ./deploy/ops/create-superuser.sh dev
#   ./deploy/ops/create-superuser.sh prod
#
# The prompt asks for a phone number and a password. That account signs into
# Django admin at /api/v1/admin/. Production asks you to type prod first.
set -euo pipefail

usage() {
  cat >&2 <<'EOF'
Usage: create-superuser.sh <dev|prod>

Creates a Django superuser for that stage. The prompt asks for a phone number
and a password. This account signs into Django admin at /api/v1/admin/.
EOF
}

stage="${1:-}"

case "$stage" in
  dev|prod) ;;
  *) usage; exit 2 ;;
esac

if [[ "$stage" == prod ]]; then
  read -r -p "Create a Django superuser on production? Type 'prod' to continue: " confirmation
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
  run --rm -it migrate \
  python manage.py createsuperuser
