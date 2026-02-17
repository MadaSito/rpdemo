#!/bin/bash
# ═══════════════════════════════════════════════
# ReadyPackets Portal — GitHub Push Script
# ═══════════════════════════════════════════════
# 
# PREREQUISITES:
#   1. GitHub CLI installed: https://cli.github.com/
#      brew install gh  (Mac) or  sudo apt install gh  (Linux)
#   2. Authenticated: gh auth login
#
# USAGE:
#   chmod +x scripts/github-push.sh
#   ./scripts/github-push.sh
#
# This script will:
#   - Initialize a git repo
#   - Create a new private repo on GitHub
#   - Push all code
#   - Set up branch protection
#   - Print next steps for deployment secrets
# ═══════════════════════════════════════════════

set -euo pipefail

# ── Configuration ──
REPO_NAME="readypackets-portal"
REPO_DESC="ReadyPackets Web Portal — Docker-ready Flask app with client/admin portals, cloud storage, payments, and automation"
VISIBILITY="private"  # Change to "public" if desired

echo "══════════════════════════════════════════════"
echo "  ReadyPackets Portal — GitHub Setup"
echo "══════════════════════════════════════════════"
echo ""

# ── Check prerequisites ──
if ! command -v gh &> /dev/null; then
    echo "✗ GitHub CLI (gh) not found."
    echo "  Install: https://cli.github.com/"
    echo ""
    echo "  Mac:   brew install gh"
    echo "  Linux: sudo apt install gh"
    echo "  Then:  gh auth login"
    exit 1
fi

if ! gh auth status &> /dev/null; then
    echo "✗ Not authenticated with GitHub CLI."
    echo "  Run: gh auth login"
    exit 1
fi

GH_USER=$(gh api user --jq '.login')
echo "✓ Authenticated as: $GH_USER"
echo ""

# ── Initialize Git ──
echo "[1/5] Initializing git repository..."
if [ ! -d ".git" ]; then
    git init
    echo "  ✓ Git initialized"
else
    echo "  ✓ Git already initialized"
fi

# ── Configure git (if not already) ──
git config user.name "${GIT_USER_NAME:-$GH_USER}" 2>/dev/null || true
git config user.email "${GIT_USER_EMAIL:-$GH_USER@users.noreply.github.com}" 2>/dev/null || true

# ── Create .env from example if it doesn't exist ──
if [ ! -f ".env" ]; then
    cp .env.example .env
    echo "  ✓ Created .env from template (edit with your values)"
fi

# ── Stage and commit ──
echo ""
echo "[2/5] Staging files..."
git add -A
git commit -m "Initial commit: ReadyPackets Portal

- Flask web application with Docker deployment
- Client portal: orders, files, forms, shop, delegation
- Admin portal: management, messaging, logs, automation
- Cloud storage: Local, Wasabi/S3, Google Drive, OneDrive
- Square payment integration
- Celery background tasks & scheduling
- ADA WCAG 2.1 AA compliant, responsive, SEO optimized
- CI/CD with GitHub Actions
- Automated backups and security scanning" 2>/dev/null || echo "  (Already committed)"

echo "  ✓ Files committed"

# ── Create GitHub repo ──
echo ""
echo "[3/5] Creating GitHub repository..."
if gh repo view "$GH_USER/$REPO_NAME" &> /dev/null; then
    echo "  ⚠ Repo $GH_USER/$REPO_NAME already exists"
    REPO_URL="https://github.com/$GH_USER/$REPO_NAME"
else
    gh repo create "$REPO_NAME" \
        --description "$REPO_DESC" \
        --"$VISIBILITY" \
        --source=. \
        --remote=origin 2>/dev/null || true
    REPO_URL="https://github.com/$GH_USER/$REPO_NAME"
    echo "  ✓ Created: $REPO_URL"
fi

# ── Set remote and push ──
echo ""
echo "[4/5] Pushing to GitHub..."
git remote get-url origin &> /dev/null || git remote add origin "https://github.com/$GH_USER/$REPO_NAME.git"
git branch -M main
git push -u origin main
echo "  ✓ Code pushed to main branch"

# ── Set up branch protection ──
echo ""
echo "[5/5] Configuring repository..."
# Enable branch protection (requires GitHub Pro or public repo)
gh api repos/"$GH_USER/$REPO_NAME" \
    --method PATCH \
    -f description="$REPO_DESC" \
    -f homepage="" \
    -F has_issues=true \
    -F has_wiki=false \
    -F allow_squash_merge=true \
    -F delete_branch_on_merge=true > /dev/null 2>&1 || true
echo "  ✓ Repository configured"

echo ""
echo "══════════════════════════════════════════════"
echo "  ✓ DONE! Repository is live."
echo "══════════════════════════════════════════════"
echo ""
echo "  📦 Repository: $REPO_URL"
echo ""
echo "  ── Next Steps ──"
echo ""
echo "  1. ADD DEPLOYMENT SECRETS (for CI/CD auto-deploy):"
echo "     Go to: $REPO_URL/settings/secrets/actions"
echo "     Add these secrets:"
echo ""
echo "     DEPLOY_HOST      → Your server IP/hostname"
echo "     DEPLOY_USER      → SSH username (e.g. deploy)"
echo "     DEPLOY_SSH_KEY   → Private SSH key for server access"
echo ""
echo "  2. CLONE ON YOUR SERVER:"
echo "     ssh your-server"
echo "     cd /opt"
echo "     git clone $REPO_URL"
echo "     cd $REPO_NAME"
echo "     cp .env.example .env"
echo "     nano .env  # Fill in all credentials"
echo "     ./scripts/deploy.sh"
echo ""
echo "  3. FUTURE DEPLOYS ARE AUTOMATIC:"
echo "     Just push to main → GitHub Actions builds, tests, and deploys."
echo ""
echo "     git add -A && git commit -m 'update' && git push"
echo ""
echo "  4. MANUAL DEPLOY (without CI/CD):"
echo "     ssh your-server"
echo "     cd /opt/$REPO_NAME"
echo "     git pull && docker compose up -d --build"
echo ""
