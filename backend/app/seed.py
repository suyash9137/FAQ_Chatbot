"""Idempotent seed script for default workspace, chatbot, legacy config, and 12 sample FAQs."""

import uuid

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.crypto import hash_password
from app.database import SessionLocal
from app.models import (
    Chatbot,
    DEFAULT_PLAN_ENTITLEMENTS,
    FAQ,
    KnowledgeRevision,
    Membership,
    Organization,
    User,
)
from app.services.config_service import get_or_create_config
from app.services.retrieval_service import normalize_text

DEFAULT_ORG_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
DEFAULT_BOT_ID = uuid.UUID("00000000-0000-0000-0000-000000000010")
DEFAULT_WIDGET_KEY = "cfq_pub_default_workspace"

SAMPLE_FAQS = [
    {
        "question": "What are your business hours?",
        "answer": "Our customer support team is available Monday through Friday, 9:00 AM to 6:00 PM EST. Messages received outside business hours are answered on the next business day.",
        "category": "Getting Started",
        "keywords": ["hours", "open", "opening times", "support hours", "schedule"],
    },
    {
        "question": "How do I create an account?",
        "answer": "Click Sign Up in the top navigation bar, enter your work email address, and choose a password of at least 12 characters. Verify your email using the link we send to activate your workspace.",
        "category": "Getting Started",
        "keywords": ["sign up", "register", "new account", "create workspace"],
    },
    {
        "question": "How do I reset my password?",
        "answer": "Select Forgot password on the login screen and enter the email associated with your account. A single-use reset link valid for 30 minutes will be emailed to you immediately.",
        "category": "Getting Started",
        "keywords": ["forgot password", "reset password", "locked out", "login help"],
    },
    {
        "question": "What is your refund policy?",
        "answer": "Annual and monthly plans are eligible for a full refund within 14 calendar days of the initial purchase. Renewal charges are non-refundable unless cancelled before the billing date.",
        "category": "Billing",
        "keywords": ["refund", "money back", "refund policy", "return payment"],
    },
    {
        "question": "Can I cancel my subscription anytime?",
        "answer": "Yes. Open Settings -> Billing -> Manage Plan and click Cancel Subscription. Your workspace stays active until the end of the current paid billing period, with no cancellation fees.",
        "category": "Billing",
        "keywords": ["cancel", "cancel subscription", "stop billing", "end plan"],
    },
    {
        "question": "Which payment methods do you accept?",
        "answer": "We accept Visa, Mastercard, American Express, and ACH bank transfers for annual invoices over $1,000. All card transactions are processed securely through Stripe.",
        "category": "Billing",
        "keywords": ["payment methods", "credit card", "visa", "mastercard", "ach invoice"],
    },
    {
        "question": "Do you offer a free trial?",
        "answer": "Yes, every new workspace includes a 14-day free trial with full access to core features. No credit card is required to start the trial.",
        "category": "Billing",
        "keywords": ["free trial", "trial period", "try free"],
    },
    {
        "question": "How long does standard shipping take?",
        "answer": "Standard domestic orders ship within 1 business day and arrive in 3 to 5 business days. Expedited 2-day shipping is available at checkout.",
        "category": "Shipping & Returns",
        "keywords": ["shipping time", "delivery time", "standard shipping", "how long delivery"],
    },
    {
        "question": "How do I track my order?",
        "answer": "Once your order ships, we email a tracking number with a live carrier link. You can also view tracking status anytime from the Orders section of your account.",
        "category": "Shipping & Returns",
        "keywords": ["track order", "tracking number", "where is my order", "package status"],
    },
    {
        "question": "Do you ship internationally?",
        "answer": "We ship to the United States, Canada, the United Kingdom, Australia, and most EU countries. International delivery takes 7 to 14 business days; customs duties are calculated at checkout.",
        "category": "Shipping & Returns",
        "keywords": ["international shipping", "ship overseas", "worldwide delivery", "eu shipping"],
    },
    {
        "question": "How is my data protected?",
        "answer": "All data is encrypted in transit using TLS 1.3 and at rest using AES-256 encryption. Access to administrative endpoints is strictly authenticated and logged.",
        "category": "Security & Privacy",
        "keywords": ["encryption", "data security", "data protection", "tls", "aes"],
    },
    {
        "question": "How can I contact human support?",
        "answer": "Email support@citefaq.example with your workspace ID and question. Standard requests receive a reply within one business day.",
        "category": "Getting Started",
        "keywords": ["contact support", "human agent", "email support", "customer service"],
    },
]


def ensure_default_workspace(db: Session) -> tuple[Organization, Chatbot]:
    get_or_create_config(db)
    org = db.execute(select(Organization).where(Organization.slug == "default-workspace")).scalar_one_or_none()
    if org is None:
        org = Organization(
            id=DEFAULT_ORG_ID,
            name="Default Workspace",
            slug="default-workspace",
            plan_tier="pro",
            entitlements=dict(DEFAULT_PLAN_ENTITLEMENTS["pro"]),
            data_retention_days=365,
        )
        db.add(org)
        db.flush()

    bot = db.execute(select(Chatbot).where(Chatbot.widget_key == DEFAULT_WIDGET_KEY)).scalar_one_or_none()
    if bot is None:
        bot = db.execute(
            select(Chatbot).where(Chatbot.organization_id == org.id, Chatbot.is_default.is_(True))
        ).scalar_one_or_none()
    if bot is None:
        bot = Chatbot(
            id=DEFAULT_BOT_ID,
            organization_id=org.id,
            name="Primary Assistant",
            slug="primary",
            description="Default workspace FAQ chatbot",
            widget_key=DEFAULT_WIDGET_KEY,
            is_default=True,
            is_active=True,
            allowed_domains=[],
            default_language="en",
            supported_languages=["en", "es", "fr", "de", "pt"],
            suggested_questions=[
                "What is your refund policy?",
                "When are you open?",
                "How do I track my order?",
            ],
            retrieval_mode="hybrid",
        )
        db.add(bot)
        db.flush()
    return org, bot


def ensure_demo_user(db: Session, org: Organization) -> User | None:
    """Idempotently create the configured demo owner account for the default workspace."""
    settings = get_settings()
    if not settings.enable_demo_login:
        return None
    email = settings.demo_user_email.strip().lower()
    password = settings.demo_user_password
    if not email or not password:
        return None
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None:
        user = User(
            email=email,
            full_name=settings.demo_user_name.strip() or "Demo Owner",
            password_hash=hash_password(password),
            is_active=True,
        )
        db.add(user)
        db.flush()
    membership = db.execute(
        select(Membership).where(Membership.organization_id == org.id, Membership.user_id == user.id)
    ).scalar_one_or_none()
    if membership is None:
        db.add(Membership(organization_id=org.id, user_id=user.id, role="owner"))
        db.flush()
    return user


def seed_database(db: Session) -> dict[str, int]:
    org, bot = ensure_default_workspace(db)
    ensure_demo_user(db, org)
    inserted = 0
    skipped = 0
    for item in SAMPLE_FAQS:
        norm_q = normalize_text(item["question"])
        exists = db.execute(
            select(FAQ.id).where(FAQ.chatbot_id == bot.id, FAQ.normalized_question == norm_q)
        ).scalar_one_or_none()
        if exists is not None:
            skipped += 1
            continue
        faq = FAQ(
            organization_id=org.id,
            chatbot_id=bot.id,
            question=item["question"],
            normalized_question=norm_q,
            answer=item["answer"],
            category=item["category"],
            keywords=item["keywords"],
            is_active=True,
            status="published",
            language="en",
            version=1,
            source_type="manual",
        )
        db.add(faq)
        db.flush()
        db.add(
            KnowledgeRevision(
                organization_id=org.id,
                faq_id=faq.id,
                version=1,
                action="created",
                question_snapshot=faq.question,
                answer_snapshot=faq.answer,
                category_snapshot=faq.category,
                status_snapshot="published",
                keywords_snapshot=item["keywords"],
                changed_by_label="seed",
                change_note="Initial sample FAQ",
            )
        )
        inserted += 1

    db.execute(
        text(
            """
            UPDATE faqs
            SET search_vector = to_tsvector(
                'simple',
                coalesce(question, '') || ' ' || coalesce(answer, '') || ' ' || coalesce(category, '') || ' ' || coalesce(keywords::text, '')
            )
            WHERE chatbot_id = :bid
            """
        ),
        {"bid": str(bot.id)},
    )
    db.commit()
    return {"inserted": inserted, "skipped": skipped}


if __name__ == "__main__":
    with SessionLocal() as session:
        summary = seed_database(session)
        print(f"Seed complete: {summary['inserted']} inserted, {summary['skipped']} skipped.")
