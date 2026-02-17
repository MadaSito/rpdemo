"""Document model with cloud storage integration."""

from datetime import datetime, timezone
from app import db


class Document(db.Model):
    __tablename__ = "documents"

    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=True)
    filename = db.Column(db.String(300), nullable=False)
    original_filename = db.Column(db.String(300), nullable=False)
    file_size = db.Column(db.BigInteger)  # bytes
    mime_type = db.Column(db.String(100))
    storage_provider = db.Column(db.String(30), default="local")  # local | wasabi | gdrive | onedrive
    storage_path = db.Column(db.String(500), nullable=False)  # full path/key in storage
    cloud_file_id = db.Column(db.String(300))  # external ID in cloud provider
    category = db.Column(db.String(50))  # upload | deliverable | form_attachment | admin_doc
    description = db.Column(db.Text)
    is_private = db.Column(db.Boolean, default=True)
    uploaded_by_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    uploaded_by = db.relationship("User", foreign_keys=[uploaded_by_id])

    @property
    def file_size_display(self):
        if not self.file_size:
            return "Unknown"
        for unit in ["B", "KB", "MB", "GB"]:
            if self.file_size < 1024:
                return f"{self.file_size:.1f} {unit}"
            self.file_size /= 1024
        return f"{self.file_size:.1f} TB"
