#!/bin/bash
# ═══════════════════════════════════════════════
# ReadyPackets Portal — Restore from Backup
# Usage: ./scripts/restore.sh <backup_timestamp>
# Example: ./scripts/restore.sh 20250217_020000
# ═══════════════════════════════════════════════

set -euo pipefail

TIMESTAMP=${1:-}
BACKUP_DIR="./backups"

if [ -z "$TIMESTAMP" ]; then
  echo "Usage: ./scripts/restore.sh <timestamp>"
  echo ""
  echo "Available backups:"
  ls -la "$BACKUP_DIR"/db_*.sql.gz 2>/dev/null | awk '{print "  " $NF}' | sed 's/.*db_/  /;s/.sql.gz//'
  exit 1
fi

echo "══════════════════════════════════════"
echo "  Restoring backup: $TIMESTAMP"
echo "══════════════════════════════════════"
echo ""
read -p "This will OVERWRITE the current database. Continue? (y/N) " confirm
if [ "$confirm" != "y" ]; then echo "Aborted."; exit 0; fi

echo ""
echo "[1/2] Restoring database..."
if [ -f "$BACKUP_DIR/db_${TIMESTAMP}.sql.gz" ]; then
  gunzip -c "$BACKUP_DIR/db_${TIMESTAMP}.sql.gz" | \
    docker compose exec -T db psql -U "${DB_USER:-rpuser}" "${DB_NAME:-readypackets}"
  echo "  ✓ Database restored"
else
  echo "  ✗ Backup file not found: db_${TIMESTAMP}.sql.gz"
  exit 1
fi

echo ""
echo "[2/2] Restoring uploads..."
if [ -f "$BACKUP_DIR/uploads_${TIMESTAMP}.tar.gz" ]; then
  docker compose exec -T web tar xzf - -C / < "$BACKUP_DIR/uploads_${TIMESTAMP}.tar.gz"
  echo "  ✓ Uploads restored"
else
  echo "  ⚠ No uploads backup found (skipping)"
fi

echo ""
echo "✓ Restore complete from backup $TIMESTAMP"
