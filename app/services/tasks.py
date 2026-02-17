"""
Background Tasks (Celery)
=========================
Automation, scheduled jobs, backups, and deferred processing.
"""

import os
import subprocess
import logging
from datetime import datetime, timezone, timedelta

from app import celery_app, db

logger = logging.getLogger(__name__)


@celery_app.task
def cleanup_expired_sessions():
    """Remove expired sessions and deactivated delegations."""
    from app.models.user import DelegatedAccess
    now = datetime.now(timezone.utc)
    expired = DelegatedAccess.query.filter(
        DelegatedAccess.expires_at < now,
        DelegatedAccess.is_active == True
    ).all()
    for d in expired:
        d.is_active = False
        logger.info("DELEGATION EXPIRED | grantor=%s | delegate=%s", d.grantor_id, d.delegate_id)
    db.session.commit()
    return f"Cleaned up {len(expired)} expired delegations"


@celery_app.task
def send_pending_notifications():
    """Send queued email notifications that haven't been sent yet."""
    from app.models.notification import Notification
    from app.services.notifications import _send_email
    from app.models.user import User

    pending = Notification.query.filter(
        Notification.channel.in_(["email", "both"]),
        Notification.email_sent == False,
    ).limit(50).all()

    sent_count = 0
    for notif in pending:
        user = db.session.get(User, notif.user_id)
        if user and user.email:
            try:
                _send_email(user.email, notif.title, notif.message)
                notif.email_sent = True
                notif.email_sent_at = datetime.now(timezone.utc)
                sent_count += 1
            except Exception as e:
                logger.error("PENDING EMAIL FAILED | notif=%s | error=%s", notif.id, str(e))

    db.session.commit()
    return f"Sent {sent_count}/{len(pending)} pending notifications"


@celery_app.task
def backup_database():
    """Automated PostgreSQL backup."""
    backup_dir = "/app/backups"
    os.makedirs(backup_dir, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"readypackets_backup_{timestamp}.sql"
    filepath = os.path.join(backup_dir, filename)

    db_url = os.getenv("DATABASE_URL", "")
    if "postgresql" in db_url:
        try:
            result = subprocess.run(
                ["pg_dump", db_url, "-f", filepath],
                capture_output=True, text=True, timeout=300
            )
            if result.returncode == 0:
                logger.info("DB BACKUP SUCCESS | file=%s", filename)
                _cleanup_old_backups(backup_dir, keep=30)
                return f"Backup created: {filename}"
            else:
                logger.error("DB BACKUP FAILED | stderr=%s", result.stderr)
                return f"Backup failed: {result.stderr}"
        except Exception as e:
            logger.error("DB BACKUP EXCEPTION | %s", str(e))
            return f"Backup exception: {str(e)}"
    return "Skipped: not PostgreSQL"


@celery_app.task
def auto_update_order_status(order_id, new_status, progress=None, step=None):
    """Automation: update order status and notify client."""
    from app.models.order import Order
    from app.services.notifications import send_order_update_notification

    order = db.session.get(Order, order_id)
    if not order:
        return f"Order {order_id} not found"

    old_status = order.status
    order.update_status(new_status, progress=progress, step=step, changed_by=None,
                        note="Automated status update")
    db.session.commit()

    send_order_update_notification(order, old_status, new_status)
    logger.info("AUTO STATUS UPDATE | order=%s | %s → %s", order.order_number, old_status, new_status)
    return f"Order {order.order_number} updated to {new_status}"


@celery_app.task
def sync_files_to_cloud(user_id):
    """Sync a user's local files to their configured cloud storage."""
    from app.models.document import Document
    from app.services.storage import StorageService

    backend = StorageService.get_backend()
    docs = Document.query.filter_by(owner_id=user_id, storage_provider="local").all()
    synced = 0
    for doc in docs:
        if os.path.exists(doc.storage_path):
            try:
                with open(doc.storage_path, "rb") as f:
                    result = backend.upload(f, user_id, doc.original_filename)
                    doc.storage_provider = result["provider"]
                    doc.storage_path = result["path"]
                    doc.cloud_file_id = result.get("cloud_id")
                    synced += 1
            except Exception as e:
                logger.error("SYNC FAILED | doc=%s | error=%s", doc.id, str(e))

    db.session.commit()
    return f"Synced {synced}/{len(docs)} files for user {user_id}"


def _cleanup_old_backups(backup_dir, keep=30):
    """Keep only the most recent N backups."""
    files = sorted(
        [f for f in os.listdir(backup_dir) if f.endswith(".sql")],
        reverse=True
    )
    for old_file in files[keep:]:
        os.remove(os.path.join(backup_dir, old_file))
        logger.info("BACKUP CLEANED | removed=%s", old_file)
