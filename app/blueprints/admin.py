"""
Admin Portal Blueprint
======================
Full admin control: order management, user management, notifications,
file collection, cloud storage settings, analytics, and audit logs.
"""

import json
from flask import (Blueprint, render_template, request, jsonify,
                   redirect, url_for, abort, current_app, send_file)
from flask_login import login_required, current_user
from app import db
from app.models.user import User
from app.models.order import Order, OrderStatusHistory, FormSubmission
from app.models.document import Document
from app.models.notification import Notification, AuditLog
from app.models.questionnaire import Questionnaire, QuestionnaireResponse
from app.models.message import Message
from app.services.notifications import send_notification, send_order_update_notification
from app.services.storage import StorageService

admin_bp = Blueprint("admin", __name__)


def admin_required(f):
    """Decorator: must be admin."""
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            abort(403)
        return f(*args, **kwargs)
    return decorated


# ═══════════════════════════════════════════════
# DASHBOARD
# ═══════════════════════════════════════════════

@admin_bp.route("/")
@login_required
@admin_required
def dashboard():
    total_clients = User.query.filter_by(role="client").count()
    active_orders = Order.query.filter(Order.status.notin_(["complete", "cancelled"])).count()
    pending_submissions = FormSubmission.query.filter_by(status="submitted").count()
    recent_orders = Order.query.order_by(Order.updated_at.desc()).limit(10).all()
    recent_logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(20).all()

    return render_template("admin/dashboard.html",
                           total_clients=total_clients,
                           active_orders=active_orders,
                           pending_submissions=pending_submissions,
                           recent_orders=recent_orders,
                           recent_logs=recent_logs)


# ═══════════════════════════════════════════════
# ORDER MANAGEMENT — Status & Progress Tracking
# ═══════════════════════════════════════════════

@admin_bp.route("/orders")
@login_required
@admin_required
def orders():
    page = request.args.get("page", 1, type=int)
    status_filter = request.args.get("status", "")
    query = Order.query
    if status_filter:
        query = query.filter_by(status=status_filter)
    orders = query.order_by(Order.updated_at.desc()).paginate(page=page, per_page=20)
    return render_template("admin/orders.html", orders=orders, status_filter=status_filter)


@admin_bp.route("/orders/<int:order_id>")
@login_required
@admin_required
def order_detail(order_id):
    order = Order.query.get_or_404(order_id)
    history = order.status_history.limit(50).all()
    docs = Document.query.filter_by(order_id=order_id).all()
    submissions = FormSubmission.query.filter_by(order_id=order_id).all()
    return render_template("admin/order_detail.html", order=order,
                           history=history, documents=docs, submissions=submissions)


@admin_bp.route("/orders/create", methods=["POST"])
@login_required
@admin_required
def create_order():
    data = request.get_json() if request.is_json else request.form
    client_id = data.get("client_id", type=int) if hasattr(data.get("client_id", ""), '__class__') else int(data.get("client_id", 0))

    order = Order(
        order_number=Order.generate_order_number(),
        client_id=client_id,
        title=data.get("title", ""),
        description=data.get("description", ""),
        service_type=data.get("service_type", ""),
        plan_tier=data.get("plan_tier", ""),
        status="pending",
        progress=0,
        current_step=data.get("current_step", "Intake"),
        amount=data.get("amount"),
        estimated_delivery=data.get("estimated_delivery"),
    )

    steps = data.get("steps", "Intake,Discovery,Build,Review,Delivery")
    if isinstance(steps, str):
        order.steps = [s.strip() for s in steps.split(",")]
    else:
        order.steps = steps

    db.session.add(order)
    db.session.commit()

    AuditLog.log(action="order_create", user_id=current_user.id,
                 resource_type="order", resource_id=order.id,
                 details=f"client={client_id} | title={order.title}")

    # Notify client
    send_notification(
        client_id,
        f"New Order Created: {order.order_number}",
        f"Your order <strong>{order.title}</strong> has been created. "
        f"Track it in your portal.",
        notification_type="success", channel="both",
        sender_id=current_user.id, related_order_id=order.id,
    )

    return jsonify(success=True, order_id=order.id, order_number=order.order_number)


@admin_bp.route("/orders/<int:order_id>/update-status", methods=["POST"])
@login_required
@admin_required
def update_order_status(order_id):
    """Manually set order status, progress, and current step."""
    order = Order.query.get_or_404(order_id)
    data = request.get_json() if request.is_json else request.form

    old_status = order.status
    new_status = data.get("status", order.status)
    progress = data.get("progress", type=int)
    step = data.get("current_step", order.current_step)
    note = data.get("note", "")

    order.update_status(new_status, progress=progress, step=step,
                        changed_by=current_user.id, note=note)
    db.session.commit()

    AuditLog.log(action="order_update", user_id=current_user.id,
                 resource_type="order", resource_id=order.id,
                 details=f"{old_status} → {new_status} | progress={order.progress}%")

    # Auto-notify client
    if old_status != new_status:
        send_order_update_notification(order, old_status, new_status,
                                       admin_id=current_user.id)

    return jsonify(success=True, status=order.status, progress=order.progress)


# ═══════════════════════════════════════════════
# MESSAGING — Send to Portal Inbox & Email
# ═══════════════════════════════════════════════

@admin_bp.route("/messages/send", methods=["POST"])
@login_required
@admin_required
def send_message():
    data = request.get_json() if request.is_json else request.form
    user_id = int(data.get("user_id", 0))
    title = data.get("title", "")
    message = data.get("message", "")
    channel = data.get("channel", "both")  # portal | email | both

    notif = send_notification(
        user_id=user_id,
        title=title,
        message=message,
        notification_type="message",
        channel=channel,
        sender_id=current_user.id,
    )

    if notif:
        return jsonify(success=True, notification_id=notif.id)
    return jsonify(success=False, error="Failed to send message"), 500


@admin_bp.route("/messages/broadcast", methods=["POST"])
@login_required
@admin_required
def broadcast_message():
    """Send a message to all clients."""
    data = request.get_json()
    title = data.get("title", "")
    message = data.get("message", "")
    channel = data.get("channel", "both")

    clients = User.query.filter_by(role="client", is_active=True).all()
    sent = 0
    for client in clients:
        notif = send_notification(
            client.id, title, message,
            notification_type="message", channel=channel,
            sender_id=current_user.id,
        )
        if notif:
            sent += 1

    return jsonify(success=True, sent_count=sent, total=len(clients))


# ═══════════════════════════════════════════════
# USER MANAGEMENT
# ═══════════════════════════════════════════════

@admin_bp.route("/users")
@login_required
@admin_required
def users():
    page = request.args.get("page", 1, type=int)
    search = request.args.get("q", "")
    query = User.query
    if search:
        query = query.filter(
            (User.email.ilike(f"%{search}%")) |
            (User.first_name.ilike(f"%{search}%")) |
            (User.last_name.ilike(f"%{search}%"))
        )
    users = query.order_by(User.created_at.desc()).paginate(page=page, per_page=20)
    return render_template("admin/users.html", users=users, search=search)


@admin_bp.route("/users/<int:user_id>")
@login_required
@admin_required
def user_detail(user_id):
    user = User.query.get_or_404(user_id)
    orders = Order.query.filter_by(client_id=user_id).all()
    documents = Document.query.filter_by(owner_id=user_id).all()
    submissions = FormSubmission.query.filter_by(client_id=user_id).all()
    return render_template("admin/user_detail.html", user=user, orders=orders,
                           documents=documents, submissions=submissions)


@admin_bp.route("/users/<int:user_id>/set-storage", methods=["POST"])
@login_required
@admin_required
def set_user_storage(user_id):
    """Admin sets the cloud storage folder path for a user."""
    user = User.query.get_or_404(user_id)
    data = request.get_json()
    user.cloud_folder_path = data.get("cloud_folder_path", "")
    db.session.commit()

    AuditLog.log(action="settings_change", user_id=current_user.id,
                 resource_type="user", resource_id=user_id,
                 details=f"cloud_folder_path={user.cloud_folder_path}")

    return jsonify(success=True)


# ═══════════════════════════════════════════════
# FILE COLLECTION
# ═══════════════════════════════════════════════

@admin_bp.route("/files")
@login_required
@admin_required
def all_files():
    page = request.args.get("page", 1, type=int)
    user_filter = request.args.get("user_id", type=int)
    query = Document.query
    if user_filter:
        query = query.filter_by(owner_id=user_filter)
    docs = query.order_by(Document.created_at.desc()).paginate(page=page, per_page=30)
    clients = User.query.filter_by(role="client").order_by(User.last_name).all()
    return render_template("admin/files.html", documents=docs, clients=clients,
                           user_filter=user_filter)


# ═══════════════════════════════════════════════
# AUDIT LOGS & SECURITY
# ═══════════════════════════════════════════════

@admin_bp.route("/logs")
@login_required
@admin_required
def audit_logs():
    page = request.args.get("page", 1, type=int)
    action_filter = request.args.get("action", "")
    severity_filter = request.args.get("severity", "")
    query = AuditLog.query
    if action_filter:
        query = query.filter_by(action=action_filter)
    if severity_filter:
        query = query.filter_by(severity=severity_filter)
    logs = query.order_by(AuditLog.created_at.desc()).paginate(page=page, per_page=50)
    return render_template("admin/logs.html", logs=logs, action_filter=action_filter,
                           severity_filter=severity_filter)


# ═══════════════════════════════════════════════
# FORM SUBMISSIONS REVIEW
# ═══════════════════════════════════════════════

@admin_bp.route("/submissions")
@login_required
@admin_required
def submissions():
    page = request.args.get("page", 1, type=int)
    subs = FormSubmission.query.order_by(
        FormSubmission.created_at.desc()).paginate(page=page, per_page=20)
    return render_template("admin/submissions.html", submissions=subs)


@admin_bp.route("/submissions/<int:sub_id>/review", methods=["POST"])
@login_required
@admin_required
def review_submission(sub_id):
    sub = FormSubmission.query.get_or_404(sub_id)
    sub.status = "reviewed"
    db.session.commit()
    return jsonify(success=True)


# ═══════════════════════════════════════════════
# AUTOMATION TRIGGERS
# ═══════════════════════════════════════════════

@admin_bp.route("/automation/status-update", methods=["POST"])
@login_required
@admin_required
def trigger_auto_status():
    """Schedule an automated status update for an order."""
    from app.services.tasks import auto_update_order_status
    data = request.get_json()
    order_id = data.get("order_id")
    new_status = data.get("status")
    progress = data.get("progress")
    step = data.get("current_step")
    delay = data.get("delay_seconds", 0)

    if delay > 0:
        auto_update_order_status.apply_async(
            args=[order_id, new_status],
            kwargs={"progress": progress, "step": step},
            countdown=delay,
        )
    else:
        auto_update_order_status.delay(order_id, new_status,
                                        progress=progress, step=step)

    return jsonify(success=True, message=f"Automation scheduled for order {order_id}")


# ═══════════════════════════════════════════════
# QUESTIONNAIRES
# ═══════════════════════════════════════════════

@admin_bp.route("/questionnaires")
@login_required
@admin_required
def questionnaires():
    page = request.args.get("page", 1, type=int)
    qs = Questionnaire.query.order_by(Questionnaire.created_at.desc()).paginate(page=page, per_page=20)
    clients = User.query.filter_by(role="client", is_active=True).order_by(User.last_name).all()
    return render_template("admin/questionnaires.html", questionnaires=qs, clients=clients)


@admin_bp.route("/questionnaires/create", methods=["POST"])
@login_required
@admin_required
def create_questionnaire():
    data = request.get_json()
    if not data:
        return jsonify(success=False, error="Invalid request."), 400

    title = data.get("title", "").strip()
    description = data.get("description", "").strip()
    questions = data.get("questions", [])
    assigned_to_id = data.get("assigned_to_id")
    order_id = data.get("order_id")

    if not title or not questions:
        return jsonify(success=False, error="Title and at least one question are required."), 400

    q = Questionnaire(
        title=title,
        description=description,
        created_by_id=current_user.id,
        assigned_to_id=assigned_to_id,
        order_id=order_id,
    )
    q.questions = questions
    db.session.add(q)
    db.session.commit()

    AuditLog.log(action="questionnaire_create", user_id=current_user.id,
                 resource_type="questionnaire", resource_id=q.id,
                 details=f"title={title} | questions={len(questions)}")

    if assigned_to_id:
        send_notification(
            assigned_to_id,
            f"New Questionnaire: {title}",
            f"You have a new questionnaire to fill out: <strong>{title}</strong>. "
            f"Please visit your portal to complete it.",
            notification_type="info", channel="both",
            sender_id=current_user.id,
        )

    return jsonify(success=True, questionnaire_id=q.id)


@admin_bp.route("/questionnaires/<int:q_id>/responses")
@login_required
@admin_required
def questionnaire_responses(q_id):
    q = Questionnaire.query.get_or_404(q_id)
    responses = QuestionnaireResponse.query.filter_by(questionnaire_id=q_id).order_by(
        QuestionnaireResponse.created_at.desc()).all()
    return render_template("admin/questionnaire_responses.html", questionnaire=q, responses=responses)


# ═══════════════════════════════════════════════
# FILE DOWNLOAD (Admin)
# ═══════════════════════════════════════════════

@admin_bp.route("/files/<int:doc_id>/download")
@login_required
@admin_required
def download_file(doc_id):
    doc = Document.query.get_or_404(doc_id)
    backend = StorageService.get_backend()
    file_obj = backend.download(doc.storage_path)
    if file_obj is None:
        abort(404)

    AuditLog.log(action="file_download", user_id=current_user.id,
                 resource_type="document", resource_id=doc.id,
                 details=f"file={doc.original_filename}")

    return send_file(file_obj, download_name=doc.original_filename,
                     as_attachment=True, mimetype=doc.mime_type)


# ═══════════════════════════════════════════════
# MESSAGING CENTER (Admin)
# ═══════════════════════════════════════════════

@admin_bp.route("/messaging")
@login_required
@admin_required
def messaging():
    client_id = request.args.get("client_id", type=int)
    clients = User.query.filter_by(role="client", is_active=True).order_by(User.last_name).all()
    messages = []
    selected_client = None
    if client_id:
        selected_client = User.query.get(client_id)
        messages = Message.query.filter(
            ((Message.sender_id == current_user.id) & (Message.recipient_id == client_id)) |
            ((Message.sender_id == client_id) & (Message.recipient_id == current_user.id))
        ).filter(Message.parent_id.is_(None)).order_by(Message.created_at.desc()).all()
        Message.query.filter_by(recipient_id=current_user.id, sender_id=client_id, is_read=False).update({"is_read": True})
        db.session.commit()
    return render_template("admin/messaging.html", clients=clients, messages=messages,
                           selected_client=selected_client)


@admin_bp.route("/messaging/send", methods=["POST"])
@login_required
@admin_required
def send_direct_message():
    data = request.get_json()
    if not data:
        return jsonify(success=False, error="Invalid request."), 400

    recipient_id = data.get("recipient_id")
    subject = data.get("subject", "").strip()
    body = data.get("body", "").strip()
    order_id = data.get("order_id")
    parent_id = data.get("parent_id")

    if not recipient_id or not subject or not body:
        return jsonify(success=False, error="Recipient, subject, and body are required."), 400

    msg = Message(
        sender_id=current_user.id,
        recipient_id=recipient_id,
        subject=subject,
        body=body,
        order_id=order_id,
        parent_id=parent_id,
    )
    db.session.add(msg)
    db.session.commit()

    send_notification(
        recipient_id,
        f"New Message: {subject}",
        body[:200],
        notification_type="message", channel="both",
        sender_id=current_user.id,
    )

    return jsonify(success=True, message_id=msg.id)
