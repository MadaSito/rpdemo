"""Authentication blueprint — login, register, logout."""

from datetime import datetime, timezone
from flask import Blueprint, request, jsonify, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user
from app import db
from app.models.user import User
from app.models.notification import AuditLog

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("client.dashboard") if not current_user.is_admin
                        else url_for("admin.dashboard"))

    if request.method == "POST":
        data = request.get_json() if request.is_json else request.form
        email = data.get("email", "").strip().lower()
        password = data.get("password", "")

        user = User.query.filter_by(email=email).first()

        if user and user.check_password(password) and user.is_active:
            login_user(user, remember=data.get("remember", False))
            user.last_login = datetime.now(timezone.utc)
            db.session.commit()

            AuditLog.log(action="login", user_id=user.id, resource_type="user",
                         resource_id=user.id, severity="info")

            if request.is_json:
                dest = url_for("admin.dashboard") if user.is_admin else url_for("client.dashboard")
                return jsonify(success=True, redirect=dest)
            return redirect(url_for("admin.dashboard") if user.is_admin
                            else url_for("client.dashboard"))
        else:
            AuditLog.log(action="login_failed", details=f"email={email}",
                         severity="warning")
            if request.is_json:
                return jsonify(success=False, error="Invalid email or password."), 401
            flash("Invalid email or password.", "error")

    # GET: render login page
    from flask import render_template
    return render_template("auth/login.html")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        data = request.get_json() if request.is_json else request.form
        email = data.get("email", "").strip().lower()
        password = data.get("password", "")
        first_name = data.get("first_name", "").strip()
        last_name = data.get("last_name", "").strip()

        if User.query.filter_by(email=email).first():
            if request.is_json:
                return jsonify(success=False, error="Email already registered."), 409
            flash("Email already registered.", "error")
            from flask import render_template
            return render_template("auth/register.html")

        if len(password) < 8:
            if request.is_json:
                return jsonify(success=False, error="Password must be at least 8 characters."), 400
            flash("Password must be at least 8 characters.", "error")
            from flask import render_template
            return render_template("auth/register.html")

        user = User(
            email=email,
            first_name=first_name,
            last_name=last_name,
            phone=data.get("phone", ""),
            company=data.get("company", ""),
            role="client",
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        AuditLog.log(action="register", user_id=user.id, resource_type="user",
                     resource_id=user.id, severity="info")

        login_user(user)
        if request.is_json:
            return jsonify(success=True, redirect=url_for("client.dashboard"))
        return redirect(url_for("client.dashboard"))

    from flask import render_template
    return render_template("auth/register.html")


@auth_bp.route("/logout")
@login_required
def logout():
    AuditLog.log(action="logout", user_id=current_user.id, resource_type="user",
                 resource_id=current_user.id, severity="info")
    logout_user()
    return redirect(url_for("public.home"))
