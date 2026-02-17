"""
Notification Service
====================
Send notifications to portal inbox and/or email.
Supports both manual (admin) and automatic (system) notifications.
"""

import logging
from datetime import datetime, timezone
from flask import current_app, render_template_string
from flask_mail import Message
from app import db, mail
from app.models.notification import Notification, AuditLog

logger = logging.getLogger(__name__)

EMAIL_TEMPLATE = """
<div style="font-family:'DM Sans',sans-serif;max-width:600px;margin:0 auto;background:#fafaf8;padding:32px;">
  <div style="text-align:center;margin-bottom:24px;">
    <h1 style="font-family:Georgia,serif;color:#2D5A3D;font-size:1.5rem;">ReadyPackets</h1>
  </div>
  <div style="background:white;border:1px solid #e5e2dc;border-radius:12px;padding:28px;">
    <h2 style="font-size:1.15rem;margin-bottom:12px;">{{ title }}</h2>
    <div style="color:#4a4a4a;line-height:1.65;">{{ message }}</div>
  </div>
  <p style="text-align:center;color:#696969;font-size:0.8rem;margin-top:20px;">
    &copy; {{ year }} ReadyPackets Consulting LLC
  </p>
</div>
"""


def send_notification(user_id, title, message, notification_type="info",
                      channel="both", sender_id=None, related_order_id=None):
    """
    Send a notification to a user via portal inbox and/or email.
    
    Args:
        user_id: Target user ID
        title: Notification title
        message: Notification body (supports HTML in email)
        notification_type: info | success | warning | alert | order_update | message
        channel: portal | email | both
        sender_id: Who sent it (None for system)
        related_order_id: Link to an order (optional)
    """
    from app.models.user import User
    user = db.session.get(User, user_id)
    if not user:
        logger.warning("NOTIFICATION FAILED | user_id=%s not found", user_id)
        return None

    # Create portal notification
    notif = Notification(
        user_id=user_id,
        sender_id=sender_id,
        title=title,
        message=message,
        notification_type=notification_type,
        channel=channel,
        related_order_id=related_order_id,
    )
    db.session.add(notif)
    db.session.flush()

    # Send email if requested
    if channel in ("email", "both"):
        try:
            _send_email(user.email, title, message)
            notif.email_sent = True
            notif.email_sent_at = datetime.now(timezone.utc)
            logger.info("EMAIL SENT | to=%s | subject=%s", user.email, title)
        except Exception as e:
            logger.error("EMAIL FAILED | to=%s | error=%s", user.email, str(e))

    db.session.commit()

    AuditLog.log(
        action="notification_sent",
        user_id=sender_id,
        resource_type="notification",
        resource_id=notif.id,
        details=f"To: {user.email} | Type: {notification_type} | Channel: {channel}",
    )

    return notif


def send_bulk_notification(user_ids, title, message, **kwargs):
    """Send notification to multiple users."""
    results = []
    for uid in user_ids:
        result = send_notification(uid, title, message, **kwargs)
        results.append(result)
    return results


def send_order_update_notification(order, old_status, new_status, admin_id=None):
    """Automatically notify client when their order status changes."""
    status_messages = {
        "confirmed": "Your order has been confirmed and is being processed.",
        "in_progress": f"Your order is now in progress. Current step: {order.current_step or 'Starting'}.",
        "review": "Your order is under review. We'll update you shortly.",
        "revision": "Revisions have been made to your order. Please check your portal.",
        "complete": "Your order is complete! You can download your deliverables from your portal.",
        "cancelled": "Your order has been cancelled. Please contact us if you have questions.",
    }
    msg = status_messages.get(new_status, f"Your order status has been updated to: {new_status}.")
    title = f"Order {order.order_number} — Status Update"

    return send_notification(
        user_id=order.client_id,
        title=title,
        message=f"{msg}<br><br>Progress: {order.progress}%",
        notification_type="order_update",
        channel="both",
        sender_id=admin_id,
        related_order_id=order.id,
    )


def _send_email(to_email, subject, body):
    """Internal: send a single email."""
    html = render_template_string(
        EMAIL_TEMPLATE,
        title=subject,
        message=body,
        year=datetime.now(timezone.utc).year,
    )
    msg = Message(subject=subject, recipients=[to_email], html=html)
    mail.send(msg)
