# src/database/models.py
import enum
import uuid

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import relationship

# --- IMPORT BASE & GUID FROM SESSION ---
from src.core.database.session import GUID, Base

# Security: Encryption wrapper for OTPs (Kept for security)
from src.core.security.encryption import protector


# --- ENUMS ---
class UserRole(str, enum.Enum):
    CLIENT = "CLIENT"  # End-user (e.g., coach, clinic)
    PARTNER = "PARTNER"  # Agency/Campaigner providing leads
    ADMIN = "ADMIN"  # System administrator (You)


class PlanTier(str, enum.Enum):
    FREE = "FREE"
    STARTER = "STARTER"
    PRO = "PRO"


class SubscriptionStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    PAST_DUE = "PAST_DUE"
    CANCELED = "CANCELED"
    TRIAL = "TRIAL"


class LeadSource(str, enum.Enum):
    FACEBOOK = "FACEBOOK"
    FACEBOOK_AD = "FACEBOOK_AD"
    INSTAGRAM = "INSTAGRAM"
    WHATSAPP = "WHATSAPP"
    GOOGLE_ADS = "GOOGLE_ADS"
    MANUAL = "MANUAL"
    LANDING_PAGE = "LANDING_PAGE"
    SOCIAL_CAMPAIGN = "SOCIAL_CAMPAIGN"
    TELEPHONY = "TELEPHONY"


class LeadStatus(str, enum.Enum):
    NEW = "NEW"
    IN_PROGRESS = "IN_PROGRESS"
    QUALIFIED = "QUALIFIED"
    CONTACTED_PHONE = "CONTACTED_PHONE"
    CLOSED_WON = "CLOSED_WON"
    LOST = "LOST"


class MediaType(str, enum.Enum):
    AUDIO = "AUDIO"
    IMAGE = "IMAGE"
    VIDEO = "VIDEO"
    TEXT = "TEXT"


class ProcessingStatus(str, enum.Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class SessionStatus(str, enum.Enum):
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class WebhookProvider(str, enum.Enum):
    TWILIO = "TWILIO"
    VONAGE = "VONAGE"
    META = "META"
    CUSTOM = "CUSTOM"


# --- ASSOCIATION TABLES ---
# Many-to-Many relationship between Leads and Tags
lead_tag_association = Table(
    "lead_tag_association",
    Base.metadata,
    Column("lead_id", GUID(), ForeignKey("leads.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", GUID(), ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


# --- MODELS ---


class User(Base):
    __tablename__ = "users"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)

    # Security: Never query this column directly in responses. Use Pydantic to exclude it.
    hashed_password = Column(String, nullable=False)

    # NEW: Role-based Access Control (RBAC)
    role = Column(Enum(UserRole), default=UserRole.CLIENT, nullable=False, index=True)

    plan_tier = Column(Enum(PlanTier), default=PlanTier.FREE, nullable=False)
    subscription_status = Column(
        Enum(SubscriptionStatus), default=SubscriptionStatus.TRIAL, nullable=False
    )

    is_active = Column(Boolean, default=True)
    token_version = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    last_login_ip = Column(String, nullable=True)
    last_known_city = Column(String, nullable=True)
    last_known_country = Column(String, nullable=True)

    # --- Business & Usage Limits (Tier 2) ---
    monthly_ai_messages = Column(Integer, default=0, nullable=False)
    grace_period_ends_at = Column(DateTime(timezone=True), nullable=True)

    trial_ends_at = Column(DateTime(timezone=True), nullable=True)
    meshulam_transaction_id = Column(String, nullable=True)
    meshulam_process_token = Column(String, nullable=True)

    # Security: OTP is encrypted at rest
    _otp_encrypted = Column("otp_code", String, nullable=True)
    otp_expires_at = Column(DateTime, nullable=True)

    business_name = Column(String, nullable=True)
    business_type = Column(String, nullable=True)
    assigned_phone_number = Column(String, unique=True, index=True, nullable=True)
    business_profile_path = Column(String, nullable=True)  # Path to local JSON profile
    personal_whatsapp = Column(String, nullable=True)

    # NEW: Partner/Agency specific fields
    agency_name = Column(String, nullable=True)

    # NEW: Self-referential relationship (Map Clients to their Partner)
    partner_id = Column(
        GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    partner = relationship("User", remote_side=[id], backref="managed_clients")

    # NEW: Marketing Integration API Key
    marketing_api_key = Column(String, unique=True, index=True, nullable=True)

    openai_api_key = Column(String, nullable=True)

    # Relationships with Cascade Delete (GDPR: Delete user = Delete all their data)
    leads = relationship("Lead", back_populates="user", cascade="all, delete-orphan")
    media_files = relationship(
        "MediaInteraction", back_populates="user", cascade="all, delete-orphan"
    )
    integrations = relationship("Integration", back_populates="user", cascade="all, delete-orphan")
    business_profile = relationship(
        "BusinessProfile",
        uselist=False,
        back_populates="user",
        cascade="all, delete-orphan",
    )
    ai_agent = relationship(
        "AIAgent", uselist=False, back_populates="user", cascade="all, delete-orphan"
    )
    phone_numbers = relationship(
        "PhoneNumber", back_populates="owner", cascade="all, delete-orphan"
    )
    meeting_sessions = relationship(
        "MeetingSession", back_populates="user", cascade="all, delete-orphan"
    )
    tags = relationship("Tag", back_populates="user", cascade="all, delete-orphan")

    @property
    def otp_code(self):
        return protector.decrypt(self._otp_encrypted) if self._otp_encrypted else None

    @otp_code.setter
    def otp_code(self, value):
        self._otp_encrypted = protector.encrypt(value) if value else None


class Tag(Base):
    __tablename__ = "tags"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="tags")
    leads = relationship("Lead", secondary=lead_tag_association, back_populates="tags")


class PhoneNumber(Base):
    __tablename__ = "phone_numbers"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    number = Column(String, unique=True, index=True, nullable=False)
    country_code = Column(String, default="IL")
    provider = Column(String, default="twilio")
    provider_id = Column(String, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    owner_id = Column(GUID(), ForeignKey("users.id", ondelete="CASCADE"), index=True)

    owner = relationship("User", back_populates="phone_numbers")


class BusinessProfile(Base):
    __tablename__ = "business_profiles"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    business_name = Column(String, nullable=False, default="My Business")
    business_type = Column(String, default="General")
    ai_tone = Column(String, default="Professional")
    products_services = Column(Text, nullable=True)
    custom_instructions = Column(Text, nullable=True)
    operating_hours = Column(Text, nullable=True)
    location_service_area = Column(Text, nullable=True)
    sla_target_minutes = Column(Integer, default=15, server_default="15", nullable=False)

    summary_template = Column(Text, nullable=True)

    # Webhook & Integration Credentials
    webhook_api_key = Column(
        String,
        unique=True,
        index=True,
        nullable=True,
        default=lambda: uuid.uuid4().hex + uuid.uuid4().hex,
    )
    meta_page_id = Column(String, index=True, nullable=True)
    instagram_account_id = Column(String, index=True, nullable=True)
    meta_access_token = Column(Text, nullable=True)
    meta_pixel_id = Column(String, nullable=True)
    meta_capi_access_token = Column(Text, nullable=True)

    # Guided Brand DNA & Keyword Content Discovery
    brand_style = Column(Text, nullable=True)
    anti_positioning = Column(Text, nullable=True)
    content_pillars = Column(JSON, nullable=True)
    search_keywords = Column(JSON, nullable=True)
    content_discovery_enabled = Column(
        Boolean, default=False, server_default="false", nullable=False
    )
    strategy_weights = Column(JSON, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    user = relationship("User", back_populates="business_profile")


class AIAgent(Base):
    __tablename__ = "ai_agents"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    system_prompt = Column(Text, nullable=True)
    voice_id = Column(String, default="default_voice_1")
    language = Column(String, default="he-IL")
    phone_number_id = Column(
        GUID(), ForeignKey("phone_numbers.id", ondelete="SET NULL"), nullable=True
    )
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    user = relationship("User", back_populates="ai_agent")
    phone_number = relationship("PhoneNumber")


class Lead(Base):
    __tablename__ = "leads"

    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_user_lead_idempotency"),
        UniqueConstraint("user_id", "id", name="uq_leads_user_id_id"),
        ForeignKeyConstraint(
            ["user_id", "assigned_agent_id"],
            ["team_members.tenant_id", "team_members.id"],
            name="fk_leads_assigned_agent_tenant",
        ),
    )

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_agent_id = Column(GUID(), nullable=True, index=True)

    idempotency_key = Column(String, index=True, nullable=True)

    name = Column(String, nullable=True)
    phone_number = Column(String, index=True, nullable=True)
    email = Column(String, index=True, nullable=True)
    meta_sender_id = Column(String, nullable=True, index=True)
    ctwa_clid = Column(String, nullable=True)
    city = Column(String, nullable=True)

    source = Column(Enum(LeadSource), default=LeadSource.MANUAL, nullable=False)
    status = Column(Enum(LeadStatus), default=LeadStatus.NEW, nullable=False, index=True)

    bot_active = Column(Boolean, default=True, nullable=False)
    requires_human = Column(Boolean, default=False, nullable=False, index=True)

    transcription_summary = Column(Text, nullable=True)
    original_transcript = Column(Text, nullable=True)
    coach_feedback = Column(Text, nullable=True)
    suggested_reply = Column(Text, nullable=True)

    needs_followup = Column(Boolean, default=False, index=True)
    followup_date = Column(DateTime(timezone=True), nullable=True, index=True)
    qualification_score = Column(Integer, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    ai_rating = Column(Integer, nullable=True)
    ai_feedback_note = Column(Text, nullable=True)

    # NEW: Long-term conversation memory, extracted state, and diagnostic tracking
    conversation_summary = Column(Text, nullable=True)
    extracted_state = Column(JSON, nullable=True)
    summary_message_count = Column(Integer, default=0, server_default="0", nullable=False)
    diagnostic_question = Column(Text, nullable=True)
    diagnostic_answer = Column(Text, nullable=True)
    diagnostic_sent_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", back_populates="leads")
    media_files = relationship("MediaInteraction", back_populates="lead")
    sessions = relationship("MeetingSession", back_populates="lead")
    appointments = relationship("Appointment", back_populates="lead", cascade="all, delete-orphan")
    messages = relationship(
        "Message",
        back_populates="lead",
        cascade="all, delete-orphan",
        order_by="Message.created_at",
    )
    tags = relationship("Tag", secondary=lead_tag_association, back_populates="leads")


class TeamMember(Base):
    __tablename__ = "team_members"
    __table_args__ = (UniqueConstraint("tenant_id", "id", name="uq_team_members_tenant_id_id"),)

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(
        GUID(),
        ForeignKey("users.id", name="fk_team_members_tenant_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    display_name = Column(String(100), nullable=False)
    email = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True, server_default="true", nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Message(Base):
    __tablename__ = "messages"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    lead_id = Column(GUID(), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True)
    sender_type = Column(String(10), nullable=False)
    content = Column(Text, nullable=False)
    external_id = Column(String, nullable=True, unique=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    lead = relationship("Lead", back_populates="messages")


class InternalNote(Base):
    __tablename__ = "internal_notes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "lead_id"],
            ["leads.user_id", "leads.id"],
            name="fk_internal_notes_lead_tenant",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "author_agent_id"],
            ["team_members.tenant_id", "team_members.id"],
            name="fk_internal_notes_author_agent_tenant",
        ),
        Index("ix_internal_notes_tenant_lead_created", "tenant_id", "lead_id", "created_at"),
    )

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(
        GUID(),
        ForeignKey("users.id", name="fk_internal_notes_tenant_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    lead_id = Column(GUID(), nullable=False, index=True)
    author_agent_id = Column(GUID(), nullable=True)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class WebhookDLQ(Base):
    __tablename__ = "webhook_dlq"

    # NEW: Composite Index to prevent Sequential Scans during background Celery tasks
    __table_args__ = (Index("idx_dlq_pending", "is_resolved", "created_at"),)

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    provider = Column(Enum(WebhookProvider), nullable=False, index=True)
    payload = Column(JSON, nullable=False)
    error_reason = Column(Text, nullable=True)

    is_resolved = Column(Boolean, default=False, index=True)
    retry_count = Column(Integer, default=0)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class MediaInteraction(Base):
    __tablename__ = "media_interactions"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    lead_id = Column(GUID(), ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True)

    file_path = Column(String, nullable=False)
    message_text = Column(Text, nullable=True)
    media_type = Column(Enum(MediaType), default=MediaType.AUDIO, nullable=False)

    processed = Column(Boolean, default=False)
    status = Column(Enum(ProcessingStatus), default=ProcessingStatus.PENDING, index=True)
    transcription_text = Column(Text, nullable=True)
    ai_summary = Column(Text, nullable=True)
    suggested_reply = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    user = relationship("User", back_populates="media_files")
    lead = relationship("Lead", back_populates="media_files")


class Integration(Base):
    __tablename__ = "integrations"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    platform_name = Column(String, nullable=False)
    access_token = Column(String, nullable=False)
    webhook_url = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="integrations")


class MeetingSession(Base):
    __tablename__ = "meeting_sessions"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    lead_id = Column(GUID(), ForeignKey("leads.id", ondelete="CASCADE"), nullable=True, index=True)

    audio_file_path = Column(String, nullable=False)
    status = Column(Enum(SessionStatus), default=SessionStatus.QUEUED, index=True)
    transcript = Column(Text, nullable=True)
    summary = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    user = relationship("User", back_populates="meeting_sessions")
    lead = relationship("Lead", back_populates="sessions")


class PaymentTransaction(Base):
    """
    Records successful payments from Meshulam to prevent duplicate upgrades (Idempotency).
    """

    __tablename__ = "payment_transactions"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    # Meshulam specific transaction ID
    transaction_id = Column(String, unique=True, index=True, nullable=False)

    amount = Column(Integer, nullable=False)  # Stored in whole numbers (NIS)
    status = Column(String, default="SUCCESS")

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User")


class AuditLog(Base):
    """
    Centralized logging for critical actions (payments, data deletions, security events).
    """

    __tablename__ = "audit_logs"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        String, index=True, nullable=False
    )  # Kept as String to accept unmapped/deleted UUIDs
    action = Column(String, index=True, nullable=False)
    details = Column(JSON, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class PendingApproval(Base):
    """
    Holds AI-generated high-risk actions awaiting business owner (tenant) verification (HITL).
    """

    __tablename__ = "pending_approvals"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    lead_id = Column(
        GUID(),
        ForeignKey("leads.id", ondelete="CASCADE", name="fk_pending_approvals_lead_id"),
        nullable=False,
        index=True,
    )
    action_type = Column(String, nullable=False)
    draft_reply = Column(Text, nullable=False)
    action_payload = Column(JSON, nullable=True)
    status = Column(String, default="PENDING", index=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    lead = relationship("Lead")
    user = relationship("User")


class CallAnalysis(Base):
    """
    Stores post-call telephony transcripts, AI summaries, diagnostic follow-up questions,
    and action routing decisions (HITL vs. delayed WhatsApp template).
    """

    __tablename__ = "call_analyses"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    lead_id = Column(GUID(), ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True)
    call_sid = Column(String, unique=True, index=True, nullable=False)
    from_number = Column(String, nullable=False)
    to_number = Column(String, nullable=False)
    transcript = Column(Text, nullable=False)
    call_summary = Column(Text, nullable=True)
    unresolved_question = Column(Text, nullable=True)
    should_send_whatsapp = Column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    whatsapp_topic = Column(String, nullable=True)
    whatsapp_answer = Column(Text, nullable=True)
    requires_human_approval = Column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )
    confidence_score = Column(Float, default=0.0, server_default=text("0.0"), nullable=False)
    diagnostic_followup_questions = Column(JSON, nullable=True)
    outcome = Column(
        String, default="UNKNOWN", server_default=text("'UNKNOWN'"), index=True, nullable=True
    )
    primary_pain_point = Column(Text, nullable=True)
    value_drop_sent_at = Column(DateTime(timezone=True), nullable=True, index=True)
    status = Column(
        String, default="PROCESSED", server_default=text("'PROCESSED'"), index=True, nullable=False
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User")
    lead = relationship("Lead")


class Appointment(Base):
    """
    Stores confirmed appointments booked via in-chat or manual scheduling.
    """

    __tablename__ = "appointments"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    lead_id = Column(GUID(), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True)
    scheduled_at = Column(DateTime(timezone=True), nullable=False, index=True)
    status = Column(
        String, default="CONFIRMED", server_default=text("'CONFIRMED'"), index=True, nullable=False
    )
    service_name = Column(String, nullable=True)
    notes = Column(Text, nullable=True)
    reminder_sent_at = Column(DateTime(timezone=True), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    user = relationship("User")
    lead = relationship("Lead", back_populates="appointments")


class KnowledgeDocument(Base):
    """
    Represents an uploaded tenant knowledge document (PDF, Markdown, or TXT).
    """

    __tablename__ = "knowledge_documents"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(String, nullable=False)
    content_type = Column(String, nullable=False)
    status = Column(String, default="INDEXED", index=True, nullable=False)
    category = Column(
        String,
        default="business_facts",
        server_default="business_facts",
        index=True,
        nullable=False,
    )
    chunk_count = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User")
    chunks = relationship(
        "KnowledgeChunk",
        back_populates="document",
        cascade="all, delete-orphan",
    )


class KnowledgeChunk(Base):
    """
    Represents a semantic chunk of text extracted from a knowledge document,
    including embedding vectors for semantic search and metadata.
    """

    __tablename__ = "knowledge_chunks"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id = Column(
        GUID(),
        ForeignKey(
            "knowledge_documents.id", ondelete="CASCADE", name="fk_knowledge_chunks_document_id"
        ),
        nullable=False,
        index=True,
    )
    chunk_index = Column(Integer, nullable=False)
    section_title = Column(String, nullable=True)
    content = Column(Text, nullable=False)
    embedding_json = Column(JSON, nullable=True)  # Portable JSON vector storage for SQLite tests
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    document = relationship("KnowledgeDocument", back_populates="chunks")
    user = relationship("User")


class ContentSuggestion(Base):
    """
    Stores keyword-discovered web content ideas awaiting business-owner approval
    before optional ingestion into the marketing_inspiration RAG category.
    Protected by PostgreSQL FORCE ROW LEVEL SECURITY on user_id.
    """

    __tablename__ = "content_suggestions"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "url_hash",
            name="uq_content_suggestions_user_url_hash",
        ),
    )

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    source_url = Column(Text, nullable=False)
    url_hash = Column(String(64), nullable=False)
    matched_keyword = Column(String(150), nullable=True)
    source_provider = Column(String(50), default="tavily", server_default="tavily", nullable=False)
    summary_he = Column(Text, nullable=False)
    draft_post_he = Column(Text, nullable=False)
    relevance_reason = Column(Text, nullable=True)
    status = Column(
        String(20), default="PENDING", server_default="PENDING", index=True, nullable=False
    )
    ingested_document_id = Column(
        GUID(), ForeignKey("knowledge_documents.id", ondelete="SET NULL"), nullable=True
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    reviewed_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User")
    ingested_document = relationship("KnowledgeDocument")


class MarketingReportCache(Base):
    """Latest pre-computed Virtual CMO report for one tenant."""

    __tablename__ = "marketing_report_cache"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            name="uq_marketing_report_cache_user_id",
        ),
    )

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    report = Column(JSON, nullable=False)
    generated_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user = relationship("User")


class LLMUsageLog(Base):
    """
    Per-request FinOps telemetry for Gemini token consumption and estimated cost per tenant.
    """

    __tablename__ = "llm_usage_logs"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id = Column(String, index=True, nullable=False)
    lead_id = Column(String, index=True, nullable=True)
    model = Column(String, index=True, nullable=False)
    complexity = Column(String, nullable=True)

    prompt_tokens = Column(Integer, default=0, server_default="0", nullable=False)
    completion_tokens = Column(Integer, default=0, server_default="0", nullable=False)
    total_tokens = Column(Integer, default=0, server_default="0", nullable=False)
    estimated_cost_usd = Column(Float, default=0.0, server_default="0", nullable=False)
    latency_ms = Column(Float, default=0.0, server_default="0", nullable=False)

    cache_hit = Column(Boolean, default=False, server_default="false", nullable=False)
    source_action = Column(
        String, default="whatsapp_agent", server_default="whatsapp_agent", nullable=False
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
