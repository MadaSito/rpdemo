"""
Client Portal Blueprint
========================
Private portal for each client: orders, files, forms, delegation, shop.
Each client can only see their own data (or data delegated to them).
"""

import json
from flask import (Blueprint, render_template, request, jsonify, redirect,
                   url_for, flash, send_file, abort, current_app)
from flask_login import login_required, current_user
from app import db
from app.models.user import User, DelegatedAccess
from app.models.order import Order, FormSubmission
from app.models.document import Document
from app.models.notification import Notification, AuditLog
from app.models.questionnaire import Questionnaire, QuestionnaireResponse
from app.models.message import Message
from app.services.storage import StorageService

client_bp = Blueprint("client", __name__)


def require_client(f):
    """Decorator: must be authenticated client or admin."""
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return decorated


# ═══════════════════════════════════════════════
# DASHBOARD
# ═══════════════════════════════════════════════

@client_bp.route("/")
@login_required
def dashboard():
    orders = Order.query.filter_by(client_id=current_user.id).order_by(
        Order.updated_at.desc()).limit(10).all()
    unread = Notification.query.filter_by(
        user_id=current_user.id, is_read=False).count()
    recent_docs = Document.query.filter_by(
        owner_id=current_user.id).order_by(Document.created_at.desc()).limit(5).all()

    return render_template("client/dashboard.html",
                           orders=orders, unread_count=unread, recent_docs=recent_docs)


# ═══════════════════════════════════════════════
# ORDERS & TRACKING
# ═══════════════════════════════════════════════

@client_bp.route("/orders")
@login_required
def orders():
    page = request.args.get("page", 1, type=int)
    orders = Order.query.filter_by(client_id=current_user.id).order_by(
        Order.created_at.desc()).paginate(page=page, per_page=10)
    return render_template("client/orders.html", orders=orders)


@client_bp.route("/orders/<int:order_id>")
@login_required
def order_detail(order_id):
    order = Order.query.get_or_404(order_id)
    if not current_user.can_access_user(order.client_id):
        abort(403)
    history = order.status_history.limit(20).all()
    docs = Document.query.filter_by(order_id=order_id).all()
    return render_template("client/order_detail.html", order=order,
                           history=history, documents=docs)


# ═══════════════════════════════════════════════
# FILE UPLOAD & MANAGEMENT
# ═══════════════════════════════════════════════

@client_bp.route("/files")
@login_required
def files():
    docs = Document.query.filter_by(owner_id=current_user.id).order_by(
        Document.created_at.desc()).all()
    return render_template("client/files.html", documents=docs)


@client_bp.route("/files/upload", methods=["POST"])
@login_required
def upload_file():
    if "file" not in request.files:
        return jsonify(success=False, error="No file provided."), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify(success=False, error="No file selected."), 400

    # Validate extension
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in current_app.config["ALLOWED_EXTENSIONS"]:
        return jsonify(success=False, error=f"File type .{ext} not allowed."), 400

    order_id = request.form.get("order_id", type=int)
    category = request.form.get("category", "upload")
    description = request.form.get("description", "")

    try:
        backend = StorageService.get_backend()
        result = backend.upload(file, current_user.id, file.filename)

        doc = Document(
            owner_id=current_user.id,
            order_id=order_id,
            filename=file.filename.rsplit("/", 1)[-1],
            original_filename=file.filename,
            file_size=file.content_length or 0,
            mime_type=file.content_type,
            storage_provider=result["provider"],
            storage_path=result["path"],
            cloud_file_id=result.get("cloud_id"),
            category=category,
            description=description,
            uploaded_by_id=current_user.id,
        )
        db.session.add(doc)
        db.session.commit()

        AuditLog.log(action="file_upload", user_id=current_user.id,
                     resource_type="document", resource_id=doc.id,
                     details=f"file={file.filename} | provider={result['provider']}")

        return jsonify(success=True, document_id=doc.id, filename=doc.filename)

    except Exception as e:
        current_app.logger.error("FILE UPLOAD ERROR | user=%s | error=%s",
                                 current_user.id, str(e))
        return jsonify(success=False, error="Upload failed. Please try again."), 500


@client_bp.route("/files/<int:doc_id>/download")
@login_required
def download_file(doc_id):
    doc = Document.query.get_or_404(doc_id)
    if not current_user.can_access_user(doc.owner_id):
        abort(403)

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
# FORMS & SUBMISSIONS
# ═══════════════════════════════════════════════

@client_bp.route("/forms/submit", methods=["GET", "POST"])
@login_required
def submit_form():
    if request.method == "POST":
        data = request.get_json() if request.is_json else request.form.to_dict()
        order_id = data.pop("order_id", None)
        form_type = data.pop("form_type", "intake")

        submission = FormSubmission(
            order_id=order_id,
            client_id=current_user.id,
            form_type=form_type,
            form_data=json.dumps(data),
        )
        db.session.add(submission)
        db.session.commit()

        AuditLog.log(action="form_submit", user_id=current_user.id,
                     resource_type="form_submission", resource_id=submission.id)

        # Notify admins
        from app.services.notifications import send_notification
        admins = User.query.filter_by(role="admin", is_active=True).all()
        for admin in admins:
            send_notification(
                admin.id,
                f"New Form Submission from {current_user.full_name}",
                f"Type: {form_type}<br>Client: {current_user.email}",
                notification_type="info", channel="portal",
            )

        if request.is_json:
            return jsonify(success=True)
        flash("Form submitted successfully!", "success")
        return redirect(url_for("client.dashboard"))

    return render_template("client/submit_form.html")


# ═══════════════════════════════════════════════
# NOTIFICATIONS / INBOX
# ═══════════════════════════════════════════════

@client_bp.route("/inbox")
@login_required
def inbox():
    page = request.args.get("page", 1, type=int)
    notifications = Notification.query.filter_by(user_id=current_user.id).order_by(
        Notification.created_at.desc()).paginate(page=page, per_page=20)
    return render_template("client/inbox.html", notifications=notifications)


@client_bp.route("/inbox/<int:notif_id>/read", methods=["POST"])
@login_required
def mark_read(notif_id):
    notif = Notification.query.get_or_404(notif_id)
    if notif.user_id != current_user.id:
        abort(403)
    notif.is_read = True
    db.session.commit()
    return jsonify(success=True)


# ═══════════════════════════════════════════════
# DELEGATION (Share Portal Access)
# ═══════════════════════════════════════════════

@client_bp.route("/access")
@login_required
def manage_access():
    given = DelegatedAccess.query.filter_by(grantor_id=current_user.id, is_active=True).all()
    received = DelegatedAccess.query.filter_by(delegate_id=current_user.id, is_active=True).all()
    return render_template("client/access.html", delegations_given=given,
                           delegations_received=received)


@client_bp.route("/access/grant", methods=["POST"])
@login_required
def grant_access():
    data = request.get_json() if request.is_json else request.form
    delegate_email = data.get("email", "").strip().lower()
    permission = data.get("permission_level", "read")

    delegate = User.query.filter_by(email=delegate_email).first()
    if not delegate:
        return jsonify(success=False, error="User not found."), 404
    if delegate.id == current_user.id:
        return jsonify(success=False, error="Cannot delegate to yourself."), 400

    existing = DelegatedAccess.query.filter_by(
        grantor_id=current_user.id, delegate_id=delegate.id).first()
    if existing:
        existing.is_active = True
        existing.permission_level = permission
    else:
        delegation = DelegatedAccess(
            grantor_id=current_user.id,
            delegate_id=delegate.id,
            permission_level=permission,
        )
        db.session.add(delegation)

    db.session.commit()

    AuditLog.log(action="delegation_grant", user_id=current_user.id,
                 resource_type="user", resource_id=delegate.id,
                 details=f"permission={permission}")

    return jsonify(success=True, message=f"Access granted to {delegate.email}")


@client_bp.route("/access/revoke/<int:delegation_id>", methods=["POST"])
@login_required
def revoke_access(delegation_id):
    delegation = DelegatedAccess.query.get_or_404(delegation_id)
    if delegation.grantor_id != current_user.id:
        abort(403)
    delegation.is_active = False
    db.session.commit()

    AuditLog.log(action="delegation_revoke", user_id=current_user.id,
                 resource_type="user", resource_id=delegation.delegate_id)

    return jsonify(success=True)


# ═══════════════════════════════════════════════
# SHOP (Square Ecommerce)
# ═══════════════════════════════════════════════

SERVICE_NAMES = {
    "inventor": "Inventor Packet",
    "roadmap": "Business Creation Roadmap",
    "business_plan": "Business Plans",
    "sop": "SOP for Small Businesses",
    "contractor_bid": "Contractor Bids",
    "bundle": "Concept to Commerce Bundle",
}


@client_bp.route("/shop")
@login_required
def shop():
    return render_template("client/shop.html")


@client_bp.route("/shop/place-order", methods=["POST"])
@login_required
def place_order():
    from app.services.payments import create_checkout_link
    data = request.get_json()
    if not data:
        return jsonify(success=False, error="Invalid request."), 400

    service_type = data.get("service_type", "")
    plan_tier = data.get("plan_tier", "")
    amount_cents = data.get("amount_cents", 0)
    description = data.get("description", "")

    if not service_type or not plan_tier or not amount_cents:
        return jsonify(success=False, error="Missing required fields."), 400

    service_name = SERVICE_NAMES.get(service_type, service_type)
    title = f"{service_name} — {plan_tier.title()}"

    order = Order(
        order_number=Order.generate_order_number(),
        client_id=current_user.id,
        title=title,
        description=description,
        service_type=service_type,
        plan_tier=plan_tier,
        amount=amount_cents / 100,
        status="pending",
        payment_status="unpaid",
        current_step="Awaiting Payment",
    )
    db.session.add(order)
    db.session.commit()

    AuditLog.log(action="order_created", user_id=current_user.id,
                 resource_type="order", resource_id=order.id,
                 details=f"service={service_type} | tier={plan_tier} | amount=${amount_cents / 100:.2f}")

    redirect_url = url_for("client.checkout_complete", order_id=order.id, _external=True)
    line_items = [{
        "name": title,
        "quantity": 1,
        "amount_cents": amount_cents,
    }]

    result = create_checkout_link(line_items, redirect_url,
                                  order_reference=order.order_number)

    if result["success"]:
        order.square_order_id = result.get("order_id")
        db.session.commit()
        return jsonify(success=True, checkout_url=result["url"], order_id=order.id)

    return jsonify(success=True, order_id=order.id,
                   message="Order created. Payment can be completed later.")


@client_bp.route("/shop/complete")
@login_required
def checkout_complete():
    order_id = request.args.get("order_id", type=int)
    order = None
    if order_id:
        order = Order.query.get(order_id)
        if order and order.client_id != current_user.id:
            order = None
    return render_template("client/checkout_complete.html", order=order)


# ═══════════════════════════════════════════════
# QUESTIONNAIRES (Client)
# ═══════════════════════════════════════════════

@client_bp.route("/questionnaires")
@login_required
def questionnaires():
    qs = Questionnaire.query.filter(
        (Questionnaire.assigned_to_id == current_user.id) |
        (Questionnaire.assigned_to_id.is_(None))
    ).filter_by(is_active=True).order_by(Questionnaire.created_at.desc()).all()
    my_responses = {r.questionnaire_id: r for r in
                    QuestionnaireResponse.query.filter_by(client_id=current_user.id).all()}
    return render_template("client/questionnaires.html", questionnaires=qs, my_responses=my_responses)


@client_bp.route("/questionnaires/<int:q_id>")
@login_required
def questionnaire_detail(q_id):
    q = Questionnaire.query.get_or_404(q_id)
    if q.assigned_to_id and q.assigned_to_id != current_user.id:
        abort(403)
    existing = QuestionnaireResponse.query.filter_by(
        questionnaire_id=q_id, client_id=current_user.id).first()
    return render_template("client/questionnaire_fill.html", questionnaire=q, existing=existing)


@client_bp.route("/questionnaires/<int:q_id>/submit", methods=["POST"])
@login_required
def submit_questionnaire(q_id):
    q = Questionnaire.query.get_or_404(q_id)
    if q.assigned_to_id and q.assigned_to_id != current_user.id:
        abort(403)

    data = request.get_json()
    if not data:
        return jsonify(success=False, error="Invalid request."), 400

    answers = data.get("answers", {})
    existing = QuestionnaireResponse.query.filter_by(
        questionnaire_id=q_id, client_id=current_user.id).first()

    if existing:
        existing.answers = answers
        existing.status = "submitted"
    else:
        resp = QuestionnaireResponse(
            questionnaire_id=q_id,
            client_id=current_user.id,
        )
        resp.answers = answers
        db.session.add(resp)

    db.session.commit()

    AuditLog.log(action="questionnaire_submit", user_id=current_user.id,
                 resource_type="questionnaire", resource_id=q_id)

    from app.services.notifications import send_notification
    admins = User.query.filter_by(role="admin", is_active=True).all()
    for admin in admins:
        send_notification(
            admin.id,
            f"Questionnaire Response: {q.title}",
            f"{current_user.full_name} submitted a response to <strong>{q.title}</strong>.",
            notification_type="info", channel="portal",
            sender_id=current_user.id,
        )

    return jsonify(success=True)


# ═══════════════════════════════════════════════
# SALES PITCH RECORDING
# ═══════════════════════════════════════════════

@client_bp.route("/recordings")
@login_required
def recordings():
    docs = Document.query.filter_by(
        owner_id=current_user.id, category="recording"
    ).order_by(Document.created_at.desc()).all()
    return render_template("client/recordings.html", recordings=docs)


@client_bp.route("/recordings/upload", methods=["POST"])
@login_required
def upload_recording():
    if "file" not in request.files:
        return jsonify(success=False, error="No file provided."), 400

    file = request.files["file"]
    if not file.filename:
        return jsonify(success=False, error="No file selected."), 400

    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    allowed = {"mp4", "webm", "mp3", "wav", "ogg", "m4a"}
    if ext not in allowed:
        return jsonify(success=False, error=f"File type .{ext} not allowed. Use mp4, webm, mp3, wav, ogg, or m4a."), 400

    title = request.form.get("title", file.filename)
    order_id = request.form.get("order_id", type=int)

    try:
        backend = StorageService.get_backend()
        result = backend.upload(file, current_user.id, file.filename, subfolder="recordings")

        doc = Document(
            owner_id=current_user.id,
            order_id=order_id,
            filename=file.filename.rsplit("/", 1)[-1],
            original_filename=file.filename,
            file_size=file.content_length or 0,
            mime_type=file.content_type,
            storage_provider=result["provider"],
            storage_path=result["path"],
            cloud_file_id=result.get("cloud_id"),
            category="recording",
            description=title,
            uploaded_by_id=current_user.id,
        )
        db.session.add(doc)
        db.session.commit()

        AuditLog.log(action="recording_upload", user_id=current_user.id,
                     resource_type="document", resource_id=doc.id,
                     details=f"file={file.filename}")

        admins = User.query.filter_by(role="admin", is_active=True).all()
        from app.services.notifications import send_notification
        for admin in admins:
            send_notification(
                admin.id,
                f"New Recording from {current_user.full_name}",
                f"{current_user.full_name} uploaded a sales pitch recording: <strong>{title}</strong>.",
                notification_type="info", channel="portal",
                sender_id=current_user.id,
            )

        return jsonify(success=True, document_id=doc.id, filename=doc.filename)

    except Exception as e:
        current_app.logger.error("RECORDING UPLOAD ERROR | user=%s | error=%s",
                                 current_user.id, str(e))
        return jsonify(success=False, error="Upload failed. Please try again."), 500


# ═══════════════════════════════════════════════
# MESSAGING CENTER (Client)
# ═══════════════════════════════════════════════

@client_bp.route("/messages")
@login_required
def messages():
    msgs = Message.query.filter(
        (Message.sender_id == current_user.id) | (Message.recipient_id == current_user.id)
    ).filter(Message.parent_id.is_(None)).order_by(Message.created_at.desc()).all()
    Message.query.filter_by(recipient_id=current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return render_template("client/messages.html", messages=msgs)


@client_bp.route("/messages/send", methods=["POST"])
@login_required
def send_message():
    data = request.get_json()
    if not data:
        return jsonify(success=False, error="Invalid request."), 400

    subject = data.get("subject", "").strip()
    body = data.get("body", "").strip()
    parent_id = data.get("parent_id")

    if not subject or not body:
        return jsonify(success=False, error="Subject and message are required."), 400

    admins = User.query.filter_by(role="admin", is_active=True).all()
    if not admins:
        return jsonify(success=False, error="No admin available."), 500

    recipient = admins[0]

    msg = Message(
        sender_id=current_user.id,
        recipient_id=recipient.id,
        subject=subject,
        body=body,
        parent_id=parent_id,
    )
    db.session.add(msg)
    db.session.commit()

    from app.services.notifications import send_notification
    send_notification(
        recipient.id,
        f"New Message from {current_user.full_name}: {subject}",
        body[:200],
        notification_type="message", channel="portal",
        sender_id=current_user.id,
    )

    return jsonify(success=True, message_id=msg.id)


@client_bp.route("/messages/<int:msg_id>/reply", methods=["POST"])
@login_required
def reply_message(msg_id):
    parent = Message.query.get_or_404(msg_id)
    if parent.sender_id != current_user.id and parent.recipient_id != current_user.id:
        abort(403)

    data = request.get_json()
    if not data:
        return jsonify(success=False, error="Invalid request."), 400

    body = data.get("body", "").strip()
    if not body:
        return jsonify(success=False, error="Message body is required."), 400

    other_id = parent.sender_id if parent.sender_id != current_user.id else parent.recipient_id

    reply = Message(
        sender_id=current_user.id,
        recipient_id=other_id,
        subject=f"Re: {parent.subject}",
        body=body,
        parent_id=parent.id,
        order_id=parent.order_id,
    )
    db.session.add(reply)
    db.session.commit()

    from app.services.notifications import send_notification
    send_notification(
        other_id,
        f"Reply from {current_user.full_name}: {parent.subject}",
        body[:200],
        notification_type="message", channel="portal",
        sender_id=current_user.id,
    )

    return jsonify(success=True, message_id=reply.id)
