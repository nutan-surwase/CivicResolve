"""First SQLAlchemy mappings for CivicResolve's audited core tables.

These mappings are intentionally opt-in and do not replace the live SQLite
runtime. The remaining legacy tables must be mapped before a complete schema
migration or PostgreSQL cutover can be approved.
"""
from __future__ import annotations

from sqlalchemy import Boolean, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class Grievance(Base):
    __tablename__ = "grievances"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    name: Mapped[str | None] = mapped_column(String(255))
    language: Mapped[str | None] = mapped_column(String(32))
    category_id: Mapped[str | None] = mapped_column(String(128))
    category: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(Text)
    urgency: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str | None] = mapped_column(String(64))
    department: Mapped[str | None] = mapped_column(String(255))
    sensitive: Mapped[int | None] = mapped_column(Integer)
    duplicate_group: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[str | None] = mapped_column(String(64))
    due_at: Mapped[str | None] = mapped_column(String(64))
    confidence: Mapped[float | None] = mapped_column(Float)
    resolution: Mapped[str | None] = mapped_column(Text)
    disputed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    assigned_to: Mapped[str | None] = mapped_column(String(255))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)


class AuditEvent(Base):
    __tablename__ = "audit"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str | None] = mapped_column(String(128), index=True)
    actor: Mapped[str | None] = mapped_column(String(255))
    model: Mapped[str | None] = mapped_column(String(255))
    confidence: Mapped[float | None] = mapped_column(Float)
    timestamp: Mapped[str | None] = mapped_column(String(64))
    action: Mapped[str | None] = mapped_column(String(255))
    reasoning: Mapped[str | None] = mapped_column(Text)

# Remaining inventoried tables. These mappings intentionally mirror the legacy
# SQLite CREATE TABLE definitions; no new foreign keys are imposed because the
# legacy schema does not enforce them and historical data must remain loadable.
from sqlalchemy import LargeBinary, UniqueConstraint, Index


class GeocodeCache(Base):
    __tablename__ = "geocode_cache"
    cache_key: Mapped[str] = mapped_column(String, primary_key=True)
    response_json: Mapped[str] = mapped_column(Text, nullable=False)
    cached_at: Mapped[str] = mapped_column(String, nullable=False)


class ManagedOfficer(Base):
    __tablename__ = "managed_officers"
    officer_id: Mapped[str] = mapped_column(String, primary_key=True)
    department: Mapped[str] = mapped_column(String, nullable=False)
    display_name: Mapped[str] = mapped_column(String, nullable=False)
    availability: Mapped[str] = mapped_column(String, nullable=False, server_default="AVAILABLE")
    max_open_cases: Mapped[int] = mapped_column(Integer, nullable=False, server_default="20")
    is_demo: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    verification_status: Mapped[str] = mapped_column(String, nullable=False, server_default="DEMO")
    verification_reference: Mapped[str | None] = mapped_column(Text, server_default="")
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)
    department_id: Mapped[str | None] = mapped_column(String, server_default="")
    taluka_id: Mapped[str | None] = mapped_column(String, server_default="")
    taluka_name: Mapped[str | None] = mapped_column(String, server_default="")
    password_hash: Mapped[str | None] = mapped_column(Text, server_default="")
    must_change_password: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    token_hash: Mapped[str] = mapped_column(String, primary_key=True)
    session_json: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[float] = mapped_column(Float, nullable=False)
    last_seen_at: Mapped[float] = mapped_column(Float, nullable=False)
    __table_args__ = (Index("idx_auth_sessions_expiry", "expires_at"),)


class CitizenUser(Base):
    __tablename__ = "citizen_users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String, nullable=False)
    email: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    phone: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    email_verified: Mapped[int] = mapped_column(Integer, server_default="1")
    phone_verified: Mapped[int] = mapped_column(Integer, server_default="0")
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class CitizenPendingRegistration(Base):
    __tablename__ = "citizen_pending_registration"
    email: Mapped[str] = mapped_column(String, primary_key=True)
    phone: Mapped[str] = mapped_column(String, primary_key=True)
    full_name: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class SupervisorUser(Base):
    __tablename__ = "supervisor_users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String, nullable=False)
    email: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    email_verified: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class SupervisorPendingRegistration(Base):
    __tablename__ = "supervisor_pending_registration"
    email: Mapped[str] = mapped_column(String, primary_key=True)
    full_name: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class CitizenOtp(Base):
    __tablename__ = "citizen_otps"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String, nullable=False)
    phone: Mapped[str] = mapped_column(String, nullable=False)
    otp_hash: Mapped[str] = mapped_column(String, nullable=False)
    purpose: Mapped[str] = mapped_column(String, nullable=False)
    expires_at: Mapped[float] = mapped_column(Float, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    created_at: Mapped[float] = mapped_column(Float, nullable=False)


class CitizenGrievanceLink(Base):
    __tablename__ = "citizen_grievance_links"
    grievance_id: Mapped[str] = mapped_column(String, primary_key=True)
    citizen_id: Mapped[int] = mapped_column(Integer, nullable=False)


class GrievanceIdempotency(Base):
    __tablename__ = "grievance_idempotency"
    scope: Mapped[str] = mapped_column(String, primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String, primary_key=True)
    payload_hash: Mapped[str] = mapped_column(String, nullable=False)
    response_json: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    grievance_id: Mapped[str | None] = mapped_column(String)


class CitizenStatusSeen(Base):
    __tablename__ = "citizen_status_seen"
    grievance_id: Mapped[str] = mapped_column(String, primary_key=True)
    last_status: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)


class CitizenNotification(Base):
    __tablename__ = "citizen_notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    citizen_id: Mapped[int] = mapped_column(Integer, nullable=False)
    grievance_id: Mapped[str] = mapped_column(String, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    is_read: Mapped[int] = mapped_column(Integer, server_default="0")


class NotificationOutbox(Base):
    __tablename__ = "notification_outbox"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_key: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    grievance_id: Mapped[str] = mapped_column(String, nullable=False)
    citizen_id: Mapped[int] = mapped_column(Integer, nullable=False)
    channel: Mapped[str] = mapped_column(String, nullable=False)
    recipient: Mapped[str] = mapped_column(String, nullable=False)
    recipient_name: Mapped[str | None] = mapped_column(String)
    subject: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, server_default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="5")
    next_attempt_at: Mapped[float] = mapped_column(Float, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    sent_at: Mapped[str | None] = mapped_column(String)
    lease_until: Mapped[float | None] = mapped_column(Float)
    lease_token: Mapped[str | None] = mapped_column(String)


class AgentMeta(Base):
    __tablename__ = "agent_meta"
    grievance_id: Mapped[str] = mapped_column(String, primary_key=True)
    trace_id: Mapped[str | None] = mapped_column(String)
    summary: Mapped[str | None] = mapped_column(Text)
    sentiment: Mapped[str | None] = mapped_column(String)
    severity: Mapped[int | None] = mapped_column(Integer)
    affected: Mapped[int | None] = mapped_column(Integer)
    priority: Mapped[float | None] = mapped_column(Float)
    priority_reason: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column(Float)
    decision: Mapped[str | None] = mapped_column(String)
    policy_rule: Mapped[str | None] = mapped_column(String)
    policy_reason: Mapped[str | None] = mapped_column(Text)
    retrieved: Mapped[str | None] = mapped_column(Text)
    missing: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(String)
    identity_hiding: Mapped[int] = mapped_column(Integer, server_default="0")
    taluka: Mapped[str | None] = mapped_column(String)
    emb: Mapped[str | None] = mapped_column(Text)
    emb_mode: Mapped[str | None] = mapped_column(String)
    confirmed_by_citizen: Mapped[int] = mapped_column(Integer, server_default="0")
    risk_level: Mapped[str | None] = mapped_column(String)
    risk_reason: Mapped[str | None] = mapped_column(Text)
    risk_p: Mapped[float | None] = mapped_column(Float)


class AgentTrace(Base):
    __tablename__ = "agent_trace"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trace_id: Mapped[str | None] = mapped_column(String)
    grievance_id: Mapped[str | None] = mapped_column(String)
    step: Mapped[str | None] = mapped_column(String)
    kind: Mapped[str | None] = mapped_column(String)
    model: Mapped[str | None] = mapped_column(String)
    started: Mapped[str | None] = mapped_column(String)
    ended: Mapped[str | None] = mapped_column(String)
    input: Mapped[str | None] = mapped_column(Text)
    output: Mapped[str | None] = mapped_column(Text)


class WebhookLog(Base):
    __tablename__ = "webhook_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str | None] = mapped_column(String)
    event: Mapped[str | None] = mapped_column(String)
    department: Mapped[str | None] = mapped_column(String)
    target: Mapped[str | None] = mapped_column(Text)
    channel: Mapped[str | None] = mapped_column(String)
    payload: Mapped[str | None] = mapped_column(Text)
    delivery: Mapped[str | None] = mapped_column(String)
    status: Mapped[str | None] = mapped_column(String)
    timestamp: Mapped[str | None] = mapped_column(String)


class CivicNotification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str | None] = mapped_column(String)
    channel: Mapped[str | None] = mapped_column(String)
    message: Mapped[str | None] = mapped_column(Text)
    timestamp: Mapped[str | None] = mapped_column(String)


class WebhookOutbox(Base):
    __tablename__ = "webhook_outbox"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    webhook_log_id: Mapped[int] = mapped_column(Integer, nullable=False)
    target_url: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, server_default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="5")
    next_attempt_at: Mapped[float] = mapped_column(Float, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    lease_until: Mapped[float | None] = mapped_column(Float)
    lease_token: Mapped[str | None] = mapped_column(String)
    response_status: Mapped[int | None] = mapped_column(Integer)
    delivered_at: Mapped[str | None] = mapped_column(String)


class SlaAlert(Base):
    __tablename__ = "sla_alerts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str | None] = mapped_column(String)
    level: Mapped[str | None] = mapped_column(String)
    message: Mapped[str | None] = mapped_column(Text)
    timestamp: Mapped[str | None] = mapped_column(String)
    __table_args__ = (UniqueConstraint("grievance_id", "level", name="uq_sla_alert_grievance_level"),)


class OfficerNotification(Base):
    __tablename__ = "officer_notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_key: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    officer_id: Mapped[str] = mapped_column(String, nullable=False)
    grievance_id: Mapped[str] = mapped_column(String, nullable=False)
    notification_type: Mapped[str] = mapped_column(String, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    is_read: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    __table_args__ = (Index("idx_officer_notifications", "officer_id", "id"),)


class EscalationRecipient(Base):
    __tablename__ = "escalation_recipients"
    recipient_id: Mapped[str] = mapped_column(String, primary_key=True)
    department_id: Mapped[str] = mapped_column(String, nullable=False)
    recipient_name: Mapped[str] = mapped_column(String, nullable=False)
    role: Mapped[str] = mapped_column(String, nullable=False)
    endpoint_url: Mapped[str] = mapped_column(Text, nullable=False)
    verification_status: Mapped[str] = mapped_column(String, nullable=False, server_default="PENDING")
    verification_reference: Mapped[str | None] = mapped_column(Text, server_default="")
    active: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    verified_at: Mapped[str | None] = mapped_column(String)
    __table_args__ = (Index("idx_escalation_recipient_dept", "department_id", "verification_status", "active"),)


class RecurrenceAlert(Base):
    __tablename__ = "recurrence_alerts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    grievance_id: Mapped[str] = mapped_column(String, nullable=False)
    category_id: Mapped[str | None] = mapped_column(String)
    location: Mapped[str | None] = mapped_column(Text)
    related_count: Mapped[int] = mapped_column(Integer, nullable=False)
    window_days: Mapped[int] = mapped_column(Integer, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp: Mapped[str] = mapped_column(String, nullable=False)
    __table_args__ = (UniqueConstraint("grievance_id", "window_days", name="uq_recurrence_grievance_window"),)


class Incident(Base):
    __tablename__ = "incidents"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    category_id: Mapped[str | None] = mapped_column(String)
    department: Mapped[str | None] = mapped_column(String)
    location: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str | None] = mapped_column(String)
    updated_at: Mapped[str | None] = mapped_column(String)
    member_count: Mapped[int | None] = mapped_column(Integer, server_default="0")


class OfficerRoster(Base):
    __tablename__ = "officer_roster"
    officer_id: Mapped[str] = mapped_column(String, primary_key=True)
    department_id: Mapped[str] = mapped_column(String, nullable=False)
    department_name: Mapped[str] = mapped_column(String, nullable=False)
    display_name: Mapped[str] = mapped_column(String, nullable=False)
    availability: Mapped[str] = mapped_column(String, nullable=False, server_default="AVAILABLE")
    max_open_cases: Mapped[int] = mapped_column(Integer, nullable=False, server_default="20")
    is_demo: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    verification_status: Mapped[str] = mapped_column(String, nullable=False, server_default="DEMO")
    verification_reference: Mapped[str | None] = mapped_column(Text, server_default="")


class RagVector(Base):
    __tablename__ = "rag_vectors"
    embedding_mode: Mapped[str] = mapped_column(String, primary_key=True)
    model_name: Mapped[str] = mapped_column(String, primary_key=True)
    corpus_hash: Mapped[str] = mapped_column(String, primary_key=True)
    row_index: Mapped[int] = mapped_column(Integer, primary_key=True)
    case_id: Mapped[str] = mapped_column(String, nullable=False)
    vector_dim: Mapped[int] = mapped_column(Integer, nullable=False)
    vector_blob: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)
    __table_args__ = (Index("idx_rag_vectors_corpus", "embedding_mode", "model_name", "corpus_hash", "row_index"),)


class IncidentMember(Base):
    __tablename__ = "incident_members"
    incident_id: Mapped[str] = mapped_column(String, primary_key=True)
    grievance_id: Mapped[str] = mapped_column(String, primary_key=True, unique=True)
    linked_at: Mapped[str] = mapped_column(String, nullable=False)
