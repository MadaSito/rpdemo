"""Order model with progress tracking and Square integration."""

from datetime import datetime, timezone
from app import db
import json


class Order(db.Model):
    __tablename__ = "orders"

    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(30), unique=True, nullable=False, index=True)
    client_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    title = db.Column(db.String(300), nullable=False)
    description = db.Column(db.Text)
    service_type = db.Column(db.String(100))  # inventor, business_plan, sop, etc.
    plan_tier = db.Column(db.String(30))  # basic, standard, premium
    status = db.Column(db.String(30), default="pending", nullable=False)
    # pending | confirmed | in_progress | review | revision | complete | cancelled
    progress = db.Column(db.Integer, default=0)  # 0-100
    current_step = db.Column(db.String(200))
    steps_json = db.Column(db.Text)  # JSON array of step names
    amount = db.Column(db.Numeric(10, 2))
    currency = db.Column(db.String(3), default="USD")
    square_order_id = db.Column(db.String(100))
    square_payment_id = db.Column(db.String(100))
    payment_status = db.Column(db.String(30), default="unpaid")  # unpaid | paid | refunded
    estimated_delivery = db.Column(db.Date)
    delivered_at = db.Column(db.DateTime)
    notes = db.Column(db.Text)  # Internal admin notes
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))

    # Relationships
    documents = db.relationship("Document", backref="order", lazy="dynamic")
    status_history = db.relationship("OrderStatusHistory", backref="order",
                                     lazy="dynamic", order_by="OrderStatusHistory.created_at.desc()")
    form_submissions = db.relationship("FormSubmission", backref="order", lazy="dynamic")

    @property
    def steps(self):
        if self.steps_json:
            return json.loads(self.steps_json)
        return []

    @steps.setter
    def steps(self, value):
        self.steps_json = json.dumps(value)

    def update_status(self, new_status, progress=None, step=None, changed_by=None, note=None):
        """Update order status and log the change."""
        old_status = self.status
        self.status = new_status
        if progress is not None:
            self.progress = progress
        if step:
            self.current_step = step
        if new_status == "complete":
            self.progress = 100
            self.delivered_at = datetime.now(timezone.utc)

        history = OrderStatusHistory(
            order_id=self.id,
            old_status=old_status,
            new_status=new_status,
            progress=self.progress,
            current_step=self.current_step,
            changed_by_id=changed_by,
            note=note,
        )
        db.session.add(history)

    @staticmethod
    def generate_order_number():
        """Generate unique order number."""
        import random, string
        prefix = datetime.now(timezone.utc).strftime("RP-%Y%m-")
        suffix = "".join(random.choices(string.digits, k=4))
        return prefix + suffix


class OrderStatusHistory(db.Model):
    __tablename__ = "order_status_history"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=False)
    old_status = db.Column(db.String(30))
    new_status = db.Column(db.String(30), nullable=False)
    progress = db.Column(db.Integer)
    current_step = db.Column(db.String(200))
    changed_by_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    note = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    changed_by = db.relationship("User", foreign_keys=[changed_by_id])


class FormSubmission(db.Model):
    """Client-submitted forms linked to an order."""
    __tablename__ = "form_submissions"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"))
    client_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    form_type = db.Column(db.String(100))  # intake, revision, feedback
    form_data = db.Column(db.Text)  # JSON
    status = db.Column(db.String(30), default="submitted")  # submitted | reviewed | archived
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    client = db.relationship("User", foreign_keys=[client_id])
