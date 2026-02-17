#!/bin/bash
# ═══════════════════════════════════════════════
# ReadyPackets Portal — Backup Script
# Run: ./scripts/backup.sh
# Cron: 0 2 * * * /path/to/scripts/backup.sh
# ═══════════════════════════════════════════════

set -euo pipefail

BACKUP_DIR="./backups"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
RETENTION_DAYS=30

mkdir -p "$BACKUP_DIR"

echo "══════════════════════════════════════"
echo "  ReadyPackets Backup — $TIMESTAMP"
echo "══════════════════════════════════════"

# 1. Database backup
echo "[1/3] Backing up PostgreSQL..."
docker compose exec -T db pg_dump -U "${DB_USER:-rpuser}" "${DB_NAME:-readypackets}" \
  > "$BACKUP_DIR/db_${TIMESTAMP}.sql" 2>/dev/null

if [ -f "$BACKUP_DIR/db_${TIMESTAMP}.sql" ]; then
  gzip "$BACKUP_DIR/db_${TIMESTAMP}.sql"
  echo "  ✓ Database: db_${TIMESTAMP}.sql.gz"
else
  echo "  ✗ Database backup failed"
fi

# 2. Uploads backup
echo "[2/3] Backing up uploads..."
docker compose exec -T web tar czf - /app/uploads 2>/dev/null \
  > "$BACKUP_DIR/uploads_${TIMESTAMP}.tar.gz"
echo "  ✓ Uploads: uploads_${TIMESTAMP}.tar.gz"

# 3. Config backup
echo "[3/3] Backing up configuration..."
tar czf "$BACKUP_DIR/config_${TIMESTAMP}.tar.gz" \
  .env docker-compose.yml nginx.conf Dockerfile 2>/dev/null
echo "  ✓ Config: config_${TIMESTAMP}.tar.gz"

# Cleanup old backups
echo ""
echo "Cleaning up backups older than ${RETENTION_DAYS} days..."
find "$BACKUP_DIR" -name "*.gz" -mtime +${RETENTION_DAYS} -delete 2>/dev/null
find "$BACKUP_DIR" -name "*.sql" -mtime +${RETENTION_DAYS} -delete 2>/dev/null

TOTAL_SIZE=$(du -sh "$BACKUP_DIR" | cut -f1)
echo ""
echo "✓ Backup complete — Total size: $TOTAL_SIZE"
echo "  Location: $BACKUP_DIR/"
