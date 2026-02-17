# ReadyPackets Portal

Full-stack web portal for ReadyPackets Consulting LLC — a Docker-ready Flask application with client portals, admin management, cloud storage, payment processing, automated notifications, and comprehensive audit logging.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         Nginx (Reverse Proxy)                   │
│                     Port 80/443 → Flask :5000                   │
└────────────────────────────┬────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────────┐
│                     Flask Web Application                       │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────────┐   │
│  │ Public   │  │  Auth    │  │  Client  │  │    Admin     │   │
│  │ Website  │  │ (Login/  │  │  Portal  │  │   Portal     │   │
│  │ (SEO/   │  │ Register)│  │          │  │              │   │
│  │  ADA)   │  │          │  │          │  │              │   │
│  └──────────┘  └──────────┘  └──────────┘  └──────────────┘   │
│                             │                                   │
│  ┌──────────────────────────▼──────────────────────────────┐   │
│  │              Services Layer                              │   │
│  │  Storage · Notifications · Payments · Tasks              │   │
│  └──────────────────────────┬──────────────────────────────┘   │
└─────────────────────────────┼──────────────────────────────────┘
         ┌────────────────────┼────────────────────┐
         │                    │                    │
    ┌────▼─────┐       ┌─────▼────┐        ┌─────▼─────┐
    │PostgreSQL│       │  Redis   │        │  Celery   │
    │   (DB)   │       │ (Cache/  │        │ (Worker/  │
    │          │       │  Queue)  │        │   Beat)   │
    └──────────┘       └──────────┘        └───────────┘
         │                                       │
    ┌────▼──────────────────────────────────────▼─────┐
    │           Cloud Storage Backends                 │
    │   Local │ Wasabi/S3 │ Google Drive │ OneDrive    │
    └─────────────────────────────────────────────────┘
```

## Quick Start

```bash
# 1. Clone and configure
cp .env.example .env
# Edit .env with your credentials

# 2. Deploy
chmod +x scripts/*.sh
./scripts/deploy.sh

# 3. Access
# Website: http://localhost
# Admin:   http://localhost/admin
# Default: admin@readypackets.com / ChangeMe123!
```

## Feature Matrix

### Requirement Compliance

| # | Requirement | Implementation | Status |
|---|-------------|----------------|--------|
| 1 | Responsive for desktop/mobile/laptop | 7 CSS breakpoints (380px–1400px+), touch optimization, landscape fix | ✅ |
| 2 | ADA Compliant (WCAG 2.1 AA) | Skip links, ARIA landmarks, focus management, contrast AA, keyboard nav, screen reader announcements, forced-colors, reduced-motion | ✅ |
| 3 | SEO Optimized | Meta description, keywords, Open Graph, Twitter Card, JSON-LD structured data (Organization, Service, FAQ), canonical URL | ✅ |
| 4 | Notifications (auto + manual) | `NotificationService` — portal inbox + email delivery, auto order status notifications, admin manual messaging, broadcast, Celery deferred sending | ✅ |
| 5 | Detailed Logs | 3-tier logging (app.log, security.log, audit.log), `AuditLog` DB model tracks every action with user/IP/UA, rotating file handlers, admin log viewer | ✅ |
| 6 | Cloud Storage (OneDrive, GDrive, Wasabi) | `StorageService` with pluggable backends: LocalStorage, WasabiStorage (S3), GoogleDriveStorage, OneDriveStorage — admin sets per-user folder path | ✅ |
| 7 | Square Ecommerce/Payments | Catalog sync, hosted checkout links, direct payments, webhook handler for auto-confirmation | ✅ |
| 8 | Automation | Celery worker + beat scheduler: auto status updates, pending notification sender, session cleanup, database backup, file sync to cloud | ✅ |
| 9a | Private client portal | User isolation via `owner_id` foreign keys + `can_access_user()` method — clients see only their own data | ✅ |
| 9b | Delegated access | `DelegatedAccess` model with read/write/admin levels, expiration, grant/revoke UI | ✅ |
| 9c | Square ecommerce store | `/portal/shop` — catalog display + checkout via Square Payment Links | ✅ |
| 9d | Order tracking | Progress bars, step tracker, status badges, status history timeline | ✅ |
| 9e | Form submission | `/portal/forms/submit` — JSON form data, linked to orders, admin review queue | ✅ |
| 9f | Private file upload | `/portal/files/upload` — files go to user's private folder in configured cloud storage | ✅ |
| 10a | Admin status management | Manual + automated status updates with progress slider, step selector, auto client notification | ✅ |
| 10b | Admin messaging | Send to portal inbox + email, single or broadcast, configurable channel | ✅ |
| 10c | File collection | `/admin/files` — browse all client files, filter by user, download | ✅ |
| 10d | Cloud storage path config | `/admin/users/<id>/set-storage` — admin sets `cloud_folder_path` per user | ✅ |

### Docker Services

| Service | Container | Purpose |
|---------|-----------|---------|
| `web` | `readypackets-web` | Flask + Gunicorn (3 workers) |
| `db` | `readypackets-db` | PostgreSQL 16 |
| `redis` | `readypackets-redis` | Session cache, task queue, rate limiting |
| `worker` | `readypackets-worker` | Celery async tasks |
| `beat` | `readypackets-beat` | Celery scheduled tasks |
| `nginx` | `readypackets-nginx` | Reverse proxy, TLS, security headers, gzip |

### Backup & Recovery

```bash
# Manual backup
./scripts/backup.sh

# Automated (Celery runs daily at midnight)
# Also configurable via cron:
# 0 2 * * * /path/to/scripts/backup.sh

# Restore
./scripts/restore.sh 20250217_020000
```

Backups include: PostgreSQL dump (gzipped), uploads archive, configuration files. 30-day retention by default.

### Security

- CSRF protection on all forms
- Bcrypt password hashing
- Session-based auth with configurable timeout
- Security headers (CSP, HSTS, X-Frame-Options, X-Content-Type-Options)
- Rate limiting via Nginx
- Comprehensive audit trail (every login, file access, status change)
- Separate security log file
- Non-root Docker container
- Health checks on all services

### Project Structure

```
readypackets-portal/
├── app/
│   ├── __init__.py          # App factory, extensions, logging
│   ├── blueprints/
│   │   ├── auth.py          # Login, register, logout
│   │   ├── public.py        # Marketing website
│   │   ├── client.py        # Client portal (orders, files, inbox, shop)
│   │   ├── admin.py         # Admin portal (management, messaging, logs)
│   │   └── api.py           # REST API + Square webhooks
│   ├── models/
│   │   ├── user.py          # User, DelegatedAccess
│   │   ├── order.py         # Order, OrderStatusHistory, FormSubmission
│   │   ├── document.py      # Document (multi-provider storage)
│   │   └── notification.py  # Notification, AuditLog
│   ├── services/
│   │   ├── storage.py       # Local/Wasabi/GDrive/OneDrive backends
│   │   ├── notifications.py # Email + portal notification sender
│   │   ├── payments.py      # Square API integration
│   │   └── tasks.py         # Celery background tasks
│   ├── templates/           # Jinja2 templates (26 pages)
│   └── static/
│       ├── css/portal.css   # ADA-compliant responsive styles
│       └── js/portal.js     # Theme, nav, file upload, a11y
├── scripts/
│   ├── deploy.sh            # One-command deployment
│   ├── backup.sh            # Full backup (DB + files + config)
│   └── restore.sh           # Restore from backup
├── docker-compose.yml       # 6-service stack
├── Dockerfile               # Python 3.12, non-root, Gunicorn
├── nginx.conf               # Security headers, gzip, proxy
├── requirements.txt         # Python dependencies
├── .env.example             # Environment variable template
└── README.md
```
