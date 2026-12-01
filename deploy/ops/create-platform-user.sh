#!/usr/bin/env bash
# Create a platform admin login on the dev or prod VPS.
# Run this from a checkout of the repo, on the VPS:
#
#   ./deploy/ops/create-platform-user.sh dev --email you@example.com
#   ./deploy/ops/create-platform-user.sh prod --email you@example.com --role finance
#
# The password is typed at a hidden prompt, twice. It is not stored in the
# command. Role defaults to super_admin. Other roles: operations, finance,
# support, curriculum. Production asks you to type prod first.
set -euo pipefail

usage() {
  cat >&2 <<'EOF'
Usage: create-platform-user.sh <dev|prod> --email EMAIL [--role ROLE] [--first-name NAME] [--last-name NAME]

Creates a platform admin login for that stage. The password is typed at a
hidden prompt and is not stored in the command.

ROLE is one of: super_admin (default), operations, finance, support, curriculum.
EOF
}

if [[ $# -lt 1 ]]; then
  usage
  exit 2
fi

stage="$1"
shift

case "$stage" in
  dev|prod) ;;
  *) usage; exit 2 ;;
esac

email=""
role="super_admin"
first_name=""
last_name=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --email)
      email="${2:-}"
      shift 2
      ;;
    --role)
      role="${2:-}"
      shift 2
      ;;
    --first-name)
      first_name="${2:-}"
      shift 2
      ;;
    --last-name)
      last_name="${2:-}"
      shift 2
      ;;
    *)
      usage
      exit 2
      ;;
  esac
done

if [[ -z "$email" ]]; then
  echo "An email is required. Example: --email you@example.com" >&2
  usage
  exit 2
fi

case "$role" in
  super_admin|operations|finance|support|curriculum) ;;
  *)
    echo "Role must be super_admin, operations, finance, support, or curriculum." >&2
    exit 2
    ;;
esac

if [[ "$stage" == prod ]]; then
  read -r -p "Create a platform user on production? Type 'prod' to continue: " confirmation
  if [[ "$confirmation" != prod ]]; then
    echo "Cancelled."
    exit 1
  fi
fi

read -r -s -p "Password: " password
echo
read -r -s -p "Password again: " password_again
echo

if [[ -z "$password" ]]; then
  echo "Password cannot be empty." >&2
  exit 2
fi

if [[ "$password" != "$password_again" ]]; then
  echo "Passwords do not match." >&2
  exit 2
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
  run --rm migrate \
  python manage.py create_platform_user \
  --email "$email" \
  --password "$password" \
  --role "$role" \
  --first-name "$first_name" \
  --last-name "$last_name"
