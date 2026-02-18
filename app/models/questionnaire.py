"""Questionnaire model for admin-created forms that clients fill out."""

from datetime import datetime, timezone
from app import db
import json


class Questionnaire(db.Model):
    __tablename__ = "questionnaires"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(300), nullable=False)
    description = db.Column(db.Text)
    questions_json = db.Column(db.Text, nullable=False)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    assigned_to_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=True)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    created_by = db.relationship("User", foreign_keys=[created_by_id])
    assigned_to = db.relationship("User", foreign_keys=[assigned_to_id])
    order = db.relationship("Order", foreign_keys=[order_id])
    responses = db.relationship("QuestionnaireResponse", backref="questionnaire", lazy="dynamic")

    @property
    def questions(self):
        if self.questions_json:
            return json.loads(self.questions_json)
        return []

    @questions.setter
    def questions(self, value):
        self.questions_json = json.dumps(value)


class QuestionnaireResponse(db.Model):
    __tablename__ = "questionnaire_responses"

    id = db.Column(db.Integer, primary_key=True)
    questionnaire_id = db.Column(db.Integer, db.ForeignKey("questionnaires.id"), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    answers_json = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(30), default="submitted")
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    client = db.relationship("User", foreign_keys=[client_id])

    @property
    def answers(self):
        if self.answers_json:
            return json.loads(self.answers_json)
        return {}

    @answers.setter
    def answers(self, value):
        self.answers_json = json.dumps(value)
