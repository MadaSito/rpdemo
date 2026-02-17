#!/bin/bash
# ═══════════════════════════════════════════════
# ReadyPackets Portal — Server Setup (First Time)
# Run this on a fresh Ubuntu 22.04+ VPS
# Usage: curl -sSL <raw-github-url> | bash
# ═══════════════════════════════════════════════

set -euo pipefail

REPO_URL="${1:-}"
INSTALL_DIR="/opt/readypackets-portal"

echo "══════════════════════════════════════════════"
echo "  ReadyPackets Portal — Server Setup"
echo "══════════════════════════════════════════════"

# ── Install Docker if not present ──
if ! command -v docker &> /dev/null; then
    echo ""
    echo "[1/5] Installing Docker..."
    curl -fsSL https://get.docker.com | sh
    sudo usermod -aG docker "$USER"
    sudo systemctl enable docker
    echo "  ✓ Docker installed"
else
    echo "[1/5] Docker already installed ✓"
fi

# ── Install Docker Compose plugin ──
if ! docker compose version &> /dev/null; then
    echo ""
    echo "[2/5] Installing Docker Compose..."
    sudo apt-get update
    sudo apt-get install -y docker-compose-plugin
    echo "  ✓ Docker Compose installed"
else
    echo "[2/5] Docker Compose already installed ✓"
fi

# ── Install Git ──
if ! command -v git &> /dev/null; then
    echo ""
    echo "[3/5] Installing Git..."
    sudo apt-get install -y git
fi
echo "[3/5] Git ready ✓"

# ── Clone repo ──
echo ""
echo "[4/5] Setting up application..."
if [ -z "$REPO_URL" ]; then
    echo "  ⚠ No repo URL provided."
    echo "  Usage: ./server-setup.sh https://github.com/YOUR_USER/readypackets-portal.git"
    echo ""
    echo "  Or manually:"
    echo "    git clone YOUR_REPO_URL $INSTALL_DIR"
    echo "    cd $INSTALL_DIR"
    echo "    cp .env.example .env && nano .env"
    echo "    ./scripts/deploy.sh"
    exit 0
fi

if [ -d "$INSTALL_DIR" ]; then
    echo "  Directory $INSTALL_DIR already exists — pulling latest..."
    cd "$INSTALL_DIR"
    git pull origin main
else
    sudo git clone "$REPO_URL" "$INSTALL_DIR"
    sudo chown -R "$USER:$USER" "$INSTALL_DIR"
    cd "$INSTALL_DIR"
fi

# ── Configure environment ──
if [ ! -f ".env" ]; then
    cp .env.example .env
    # Generate a random secret key
    SECRET=$(openssl rand -hex 32)
    sed -i "s/generate-a-strong-random-key-here/$SECRET/" .env
    DB_PASS=$(openssl rand -hex 16)
    sed -i "s/change-this-password/$DB_PASS/" .env
    echo "  ✓ .env created with generated secrets"
    echo ""
    echo "  ⚠ IMPORTANT: Edit .env with your email and payment credentials:"
    echo "    nano $INSTALL_DIR/.env"
    echo ""
fi

# ── Setup firewall ──
echo "[5/5] Configuring firewall..."
if command -v ufw &> /dev/null; then
    sudo ufw allow 22/tcp
    sudo ufw allow 80/tcp
    sudo ufw allow 443/tcp
    sudo ufw --force enable 2>/dev/null || true
    echo "  ✓ Firewall: SSH (22), HTTP (80), HTTPS (443) open"
fi

# ── Setup automatic backups via cron ──
CRON_JOB="0 2 * * * cd $INSTALL_DIR && ./scripts/backup.sh >> /var/log/readypackets-backup.log 2>&1"
(crontab -l 2>/dev/null | grep -v readypackets; echo "$CRON_JOB") | crontab -
echo "  ✓ Daily backup cron job installed (2:00 AM)"

echo ""
echo "══════════════════════════════════════════════"
echo "  ✓ Server setup complete!"
echo "══════════════════════════════════════════════"
echo ""
echo "  To deploy:"
echo "    cd $INSTALL_DIR"
echo "    nano .env          # Add your credentials"
echo "    ./scripts/deploy.sh"
echo ""
echo "  After deploy:"
echo "    Website: http://$(hostname -I | awk '{print $1}')"
echo "    Admin:   http://$(hostname -I | awk '{print $1}')/admin"
echo ""
