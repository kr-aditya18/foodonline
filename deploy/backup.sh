#!/usr/bin/env bash
# Nightly PostGIS backup -> local ./backups -> S3 (if BACKUP_BUCKET is set).
# Cron example (as ubuntu):  0 21 * * * cd /home/ubuntu/foodonline && ./deploy/backup.sh >> backups/backup.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."

set -a; . ./.env; set +a
STAMP=$(date +%Y%m%d-%H%M%S)
FILE="backups/foodonline-${STAMP}.sql.gz"
mkdir -p backups

docker compose -f docker-compose.aws.yml exec -T db \
    pg_dump -U "${DB_USER:-foodonline}" -d "${DB_NAME:-foodonline}" | gzip > "$FILE"
echo "Backup written: $FILE ($(du -h "$FILE" | cut -f1))"

# Keep 7 days locally.
find backups -name 'foodonline-*.sql.gz' -mtime +7 -delete

if [ -n "${BACKUP_BUCKET:-}" ]; then
    docker run --rm -v "$PWD/backups:/b:ro" amazon/aws-cli \
        s3 cp "/b/$(basename "$FILE")" "s3://${BACKUP_BUCKET}/db/$(basename "$FILE")" \
        --region "${AWS_S3_REGION_NAME:-ap-south-1}"
fi
