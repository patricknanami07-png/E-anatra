#!/usr/bin/env bash
# Sauvegarde PostgreSQL + fichiers médias dans ./backups (conserve 14 jours).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p backups
STAMP=$(date +%F_%H%M)
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > "backups/db_${STAMP}.dump"
docker compose exec -T backend tar czf - -C /app media private_media > "backups/media_${STAMP}.tar.gz"
find backups -type f \( -name 'db_*.dump' -o -name 'media_*.tar.gz' \) -mtime +14 -delete
echo "Sauvegarde terminée : backups/db_${STAMP}.dump et backups/media_${STAMP}.tar.gz"
