#!/bin/bash
# Saves the trigger's GitHub token to Bitwarden Secrets Manager, then copies it from there to the Worker.
# The token is typed at a prompt that does not show it. Run it again whenever the token changes.
# With --copy it only copies the token that Bitwarden already has.
set -euo pipefail
# cf chooses the Cloudflare account by directory, so this must run where the Worker is deployed from.
cd "$(dirname "${BASH_SOURCE[0]}")"
NAME=GITHUB_TOKEN_AIRPOR_IR_POLL_TRIGGER
WORKER=airpor-ir-poll-trigger
NOTE="Fine-grained token of the airpor-ir organization (Actions: read and write), used by the Cloudflare Worker $WORKER"

if [ -z "${BWS_ACCESS_TOKEN:-}" ]; then
  BWS_ACCESS_TOKEN=$(security find-generic-password -a "$USER" -s bws-access-token -w)
fi
export BWS_ACCESS_TOKEN

# Prints one field of the secret with a name, or nothing.
field() {
  bws secret list -o json | python3 -I -c 'import json, sys
print(next((s[sys.argv[2]] for s in json.load(sys.stdin) if s["key"] == sys.argv[1]), ""))' "$1" "$2"
}

if [ "${1:-}" != --copy ]; then
  read -rsp "GitHub token: " TOKEN; echo
  case "$TOKEN" in github_pat_*) ;; *) echo "That is not a fine-grained GitHub token. Nothing was saved."; exit 1 ;; esac

  # The header goes in through a file descriptor, so that the token is not in the process list.
  status=$(curl -s -m 20 -o /dev/null -w '%{http_code}' -H @<(printf 'Authorization: Bearer %s\n' "$TOKEN") \
    https://api.github.com/repos/airpor-ir/thr-archive/actions/workflows/poll.yml || true)
  [ "$status" = 200 ] || { echo "GitHub did not accept the token (HTTP $status). Nothing was saved."; exit 1; }

  id=$(field "$NAME" id)
  if [ -n "$id" ]; then
    bws secret edit "$id" --value "$TOKEN" -o none
  else
    bws secret create "$NAME" "$TOKEN" "$(field IKA_PROXY_IKA_ARCHIVE projectId)" --note "$NOTE" -o none
  fi
  unset TOKEN
  echo "Saved to Bitwarden as $NAME."
fi

VALUE=$(field "$NAME" value)
[ -n "$VALUE" ] || { echo "Bitwarden has no $NAME."; exit 1; }
cf workers secrets update GITHUB_TOKEN --worker "$WORKER" --type secret_text --text "$VALUE" >/dev/null
echo "Copied from Bitwarden to the Worker $WORKER. trigger/src/timetable.js says what it starts and when."
