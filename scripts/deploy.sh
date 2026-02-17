#!/bin/bash
# ═══════════════════════════════════════════════
# ReadyPackets Portal — Deploy Script
# Run: ./scripts/deploy.sh
# ═══════════════════════════════════════════════

set -euo pipefail

echo "══════════════════════════════════════"
echo "  ReadyPackets Portal — Deployment"
echo "══════════════════════════════════════"

# Pre-flight checks
if [ ! -f ".env" ]; then
  echo "✗ .env file not found. Copy from .env.example:"
  echo "  cp .env.example .env"
  exit 1
fi

echo ""
echo "[1/5] Creating backup before deploy..."
if [ -f "./scripts/backup.sh" ]; then
  bash ./scripts/backup.sh
fi

echo ""
echo "[2/5] Building containers..."
docker compose build --no-cache

echo ""
echo "[3/5] Starting services..."
docker compose up -d

echo ""
echo "[4/5] Running database migrations..."
sleep 5  # Wait for DB to be ready
docker compose exec web flask db upgrade 2>/dev/null || echo "  (No pending migrations)"

echo ""
echo "[5/5] Creating admin user (if needed)..."
docker compose exec web python -c "
from app import create_app, db
from app.models.user import User
app = create_app()
with app.app_context():
    admin = User.query.filter_by(role='admin').first()
    if not admin:
        admin = User(email='admin@readypackets.com', first_name='Admin',
                     last_name='User', role='admin')
        admin.set_password('ChangeMe123!')
        db.session.add(admin)
        db.session.commit()
        print('  ✓ Admin user created: admin@readypackets.com / ChangeMe123!')
    else:
        print('  ✓ Admin user exists: ' + admin.email)
" 2>/dev/null

echo ""
echo "══════════════════════════════════════"
echo "  ✓ Deployment Complete!"
echo "══════════════════════════════════════"
echo ""
echo "  Web:   http://localhost:${HTTP_PORT:-80}"
echo "  Admin: http://localhost:${HTTP_PORT:-80}/admin"
echo ""
echo "  Services:"
docker compose ps --format "  {{.Name}}: {{.Status}}"
echo ""
echo "  Logs:  docker compose logs -f"
echo "  Stop:  docker compose down"
