#!/bin/sh
# Run on an explicitly approved Compose host with a retained private environment.
set -eu
case "${1:-}" in deploy|rollback) ;; *) exit 2 ;; esac
for ref in "$BACKEND_IMAGE" "$FRONTEND_IMAGE"; do
  printf '%s\n' "$ref" | grep -Eq '^ghcr.io/akshaykaygude/inventra-ai-(backend|frontend)@sha256:[a-f0-9]{64}$'
done
test "$SCHEMA_COMPATIBLE" = confirmed
stack() { python3 deployment/scripts/stack.py "$@"; }
dc() { docker compose --env-file deployment/private/demo.env "$@"; }
stack validate
dc pull api web
stack backup
dc stop web api
if [ "$1" = deploy ]; then stack migrate; fi
dc up --no-deps --no-build -d --wait api
dc up --no-deps --no-build --force-recreate -d --wait web
stack health
