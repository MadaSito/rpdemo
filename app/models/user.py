"""User model with role-based access and delegation support."""

from datetime import datetime, timezone
from flask_login import UserMixin
from app import db, bcrypt


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    first_name = db.Column(db.String(100), nullable=False)
    last_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(30))
    company = db.Column(db.String(200))
    role = db.Column(db.String(20), default="client", nullable=False)  # client | admin
    is_active = db.Column(db.Boolean, default=True)
    email_verified = db.Column(db.Boolean, default=False)
    cloud_folder_path = db.Column(db.String(500))  # admin-set storage location
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))
    last_login = db.Column(db.DateTime)

    # Relationships
    orders = db.relationship("Order", backref="client", lazy="dynamic",
                             foreign_keys="Order.client_id")
    documents = db.relationship("Document", backref="owner", lazy="dynamic",
                                foreign_keys="Document.owner_id")
    notifications = db.relationship("Notification", backref="recipient", lazy="dynamic",
                                    foreign_keys="Notification.user_id")
    # Delegation: users I've granted access to
    delegations_given = db.relationship(
        "DelegatedAccess", backref="grantor", lazy="dynamic",
        foreign_keys="DelegatedAccess.grantor_id"
    )
    # Delegation: portals I've been given access to
    delegations_received = db.relationship(
        "DelegatedAccess", backref="delegate", lazy="dynamic",
        foreign_keys="DelegatedAccess.delegate_id"
    )

    def set_password(self, password):
        self.password_hash = bcrypt.generate_password_hash(password).decode("utf-8")

    def check_password(self, password):
        return bcrypt.check_password_hash(self.password_hash, password)

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    @property
    def is_admin(self):
        return self.role == "admin"

    def can_access_user(self, target_user_id):
        """Check if this user can access another user's data."""
        if self.is_admin:
            return True
        if self.id == target_user_id:
            return True
        # Check delegations
        delegation = DelegatedAccess.query.filter_by(
            grantor_id=target_user_id, delegate_id=self.id, is_active=True
        ).first()
        return delegation is not None

    def __repr__(self):
        return f"<User {self.email} ({self.role})>"


class DelegatedAccess(db.Model):
    """Allows one user to grant another user access to their portal."""
    __tablename__ = "delegated_access"

    id = db.Column(db.Integer, primary_key=True)
    grantor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    delegate_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    permission_level = db.Column(db.String(20), default="read")  # read | write | admin
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    expires_at = db.Column(db.DateTime)

    __table_args__ = (
        db.UniqueConstraint("grantor_id", "delegate_id", name="uq_delegation"),
    )
