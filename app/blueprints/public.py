"""Public-facing website blueprint — homepage, packets, about, contact."""

from flask import Blueprint, render_template, request, jsonify, flash, redirect, url_for
from app import db
from app.models.notification import AuditLog

public_bp = Blueprint("public", __name__)


@public_bp.route("/")
def home():
    return render_template("public/home.html")


@public_bp.route("/packets")
def packets():
    return render_template("public/packets.html")


@public_bp.route("/packets/<slug>")
def packet_detail(slug):
    return render_template("public/packet_detail.html", slug=slug)


@public_bp.route("/about")
def about():
    return render_template("public/about.html")


@public_bp.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        data = request.form
        # Log the inquiry
        AuditLog.log(
            action="contact_form_submit",
            details=f"name={data.get('first_name')} {data.get('last_name')} | "
                    f"email={data.get('email')} | service={data.get('service')}",
            severity="info",
        )

        # Send notification to admin
        from app.services.notifications import send_notification
        from app.models.user import User
        admins = User.query.filter_by(role="admin", is_active=True).all()
        for admin in admins:
            send_notification(
                user_id=admin.id,
                title="New Contact Form Submission",
                message=f"<strong>{data.get('first_name')} {data.get('last_name')}</strong> "
                        f"({data.get('email')})<br>"
                        f"Service: {data.get('service')}<br>"
                        f"Plan: {data.get('plan')}<br>"
                        f"Message: {data.get('description', 'N/A')}",
                notification_type="info",
                channel="both",
            )

        if request.headers.get("Accept") == "application/json":
            return jsonify(success=True, message="Thank you! We'll be in touch within 24 hours.")
        flash("Thank you! We'll be in touch within 24 hours.", "success")
        return redirect(url_for("public.contact"))

    return render_template("public/contact.html")


@public_bp.route("/privacy-policy")
def privacy_policy():
    return render_template("public/privacy.html")
