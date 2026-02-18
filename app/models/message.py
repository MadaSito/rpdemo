"""Message model for admin-client messaging center."""

from datetime import datetime, timezone
from app import db


class Message(db.Model):
    __tablename__ = "messages"

    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    recipient_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    subject = db.Column(db.String(300), nullable=False)
    body = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, default=False)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=True)
    parent_id = db.Column(db.Integer, db.ForeignKey("messages.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    sender = db.relationship("User", foreign_keys=[sender_id])
    recipient = db.relationship("User", foreign_keys=[recipient_id])
    order = db.relationship("Order", foreign_keys=[order_id])
    replies = db.relationship("Message", backref=db.backref("parent", remote_side=[id]), lazy="dynamic")
