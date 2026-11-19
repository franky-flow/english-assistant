#!/usr/bin/env bash
# End-to-end smoke test against the deployed app: login → write → practise → review (frontend/e2e/).
# Creates a throwaway user on the server and always deletes it afterwards (its data cascades).
set -euo pipefail
cd "$(dirname "$0")/.."
source .deploy

user="smoke$(date +%s)"
password="$(openssl rand -hex 12)"
compose="cd $REMOTE_PATH && docker compose -f $COMPOSE_FILE"

cleanup() {
  ssh "$REMOTE_HOST" "$compose exec -T db sh -c 'psql -U \$POSTGRES_USER -d \$POSTGRES_DB -qAt -c \"DELETE FROM users WHERE username = '\''$user'\''\"'" \
    && echo "Deleted $user"
}
trap cleanup EXIT

ssh "$REMOTE_HOST" "$compose exec -T -e EA_PASSWORD='$password' api python -m app.cli create-user $user --display-name Smoke" >/dev/null
echo "Created $user"
cd frontend
E2E_BASE_URL="${APP_URL%/assistant/}" E2E_USER="$user" E2E_PASSWORD="$password" fnm exec --using 22 npx playwright test "$@"
