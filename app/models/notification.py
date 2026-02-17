"""Notification and Audit Log models."""

from datetime import datetime, timezone
from app import db


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    title = db.Column(db.String(300), nullable=False)
    message = db.Column(db.Text, nullable=False)
    notification_type = db.Column(db.String(30), default="info")
    # info | success | warning | alert | order_update | message
    channel = db.Column(db.String(20), default="portal")  # portal | email | both
    is_read = db.Column(db.Boolean, default=False)
    email_sent = db.Column(db.Boolean, default=False)
    email_sent_at = db.Column(db.DateTime)
    related_order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    sender = db.relationship("User", foreign_keys=[sender_id])
    related_order = db.relationship("Order", foreign_keys=[related_order_id])


class AuditLog(db.Model):
    """Comprehensive audit trail for security and compliance."""
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    action = db.Column(db.String(100), nullable=False)
    # login | logout | login_failed | password_change | order_create | order_update
    # file_upload | file_download | file_delete | delegation_grant | delegation_revoke
    # admin_action | notification_sent | payment_received | settings_change
    resource_type = db.Column(db.String(50))  # user | order | document | notification
    resource_id = db.Column(db.Integer)
    details = db.Column(db.Text)  # JSON with extra context
    ip_address = db.Column(db.String(45))
    user_agent = db.Column(db.String(300))
    severity = db.Column(db.String(20), default="info")  # info | warning | critical
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    user = db.relationship("User", foreign_keys=[user_id])

    @staticmethod
    def log(action, user_id=None, resource_type=None, resource_id=None,
            details=None, ip_address=None, user_agent=None, severity="info"):
        """Create an audit log entry."""
        from flask import request as req
        entry = AuditLog(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            ip_address=ip_address or (req.remote_addr if req else None),
            user_agent=user_agent or (req.headers.get("User-Agent", "")[:300] if req else None),
            severity=severity,
        )
        db.session.add(entry)
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()
