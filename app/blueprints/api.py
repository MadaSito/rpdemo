"""
REST API Blueprint
==================
JSON endpoints for frontend AJAX calls, webhooks, and integrations.
"""

from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from app import db, csrf
from app.models.notification import Notification
from app.models.order import Order

api_bp = Blueprint("api", __name__)


@api_bp.route("/notifications/unread-count")
@login_required
def unread_count():
    count = Notification.query.filter_by(
        user_id=current_user.id, is_read=False).count()
    return jsonify(count=count)


@api_bp.route("/notifications/mark-all-read", methods=["POST"])
@login_required
def mark_all_read():
    Notification.query.filter_by(
        user_id=current_user.id, is_read=False
    ).update({"is_read": True})
    db.session.commit()
    return jsonify(success=True)


@api_bp.route("/orders/<int:order_id>/progress")
@login_required
def order_progress(order_id):
    order = Order.query.get_or_404(order_id)
    if not current_user.can_access_user(order.client_id) and not current_user.is_admin:
        return jsonify(error="Forbidden"), 403
    return jsonify(
        order_number=order.order_number,
        status=order.status,
        progress=order.progress,
        current_step=order.current_step,
        steps=order.steps,
    )


@api_bp.route("/webhooks/square", methods=["POST"])
@csrf.exempt
def square_webhook():
    """Handle Square payment webhooks."""
    import json, logging
    logger = logging.getLogger(__name__)
    data = request.get_json(silent=True)
    if not data:
        return jsonify(error="Invalid payload"), 400

    event_type = data.get("type", "")
    logger.info("SQUARE WEBHOOK | type=%s", event_type)

    if event_type == "payment.completed":
        payment = data.get("data", {}).get("object", {}).get("payment", {})
        reference_id = payment.get("reference_id", "")
        if reference_id:
            order = Order.query.filter_by(order_number=reference_id).first()
            if order:
                order.payment_status = "paid"
                order.square_payment_id = payment.get("id")
                if order.status == "pending":
                    order.update_status("confirmed", progress=5,
                                        step="Payment Received", note="Auto via Square webhook")
                db.session.commit()

                from app.services.notifications import send_notification
                send_notification(
                    order.client_id,
                    f"Payment Received — {order.order_number}",
                    "Your payment has been received. We're getting started!",
                    notification_type="success", channel="both",
                    related_order_id=order.id,
                )

    return jsonify(status="ok"), 200
