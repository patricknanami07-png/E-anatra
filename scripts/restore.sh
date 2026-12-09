#!/usr/bin/env bash
# Restauration : scripts/restore.sh backups/db_XXXX.dump [backups/media_XXXX.tar.gz]
set -euo pipefail
cd "$(dirname "$0")/.."
DB_FILE="${1:?Usage: scripts/restore.sh backups/db_XXXX.dump [backups/media_XXXX.tar.gz]}"
MEDIA_FILE="${2:-}"
read -r -p "Ceci ÉCRASE la base actuelle. Tapez OUI pour continuer : " ok
[ "$ok" = "OUI" ] || { echo "Annulé."; exit 1; }
docker compose stop backend
docker compose exec -T db sh -c 'dropdb -U "$POSTGRES_USER" --if-exists "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner' < "$DB_FILE"
docker compose start backend
if [ -n "$MEDIA_FILE" ]; then
  docker compose exec -T backend tar xzf - -C /app < "$MEDIA_FILE"
fi
echo "Restauration terminée."
