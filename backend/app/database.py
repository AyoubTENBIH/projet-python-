from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings


engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    """Classe de base de tous les modèles SQLAlchemy."""


def migrate_messages() -> None:
    """Ajoute les colonnes WhatsApp à une table messages déjà existante."""
    statements = [
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS campaign_id INTEGER REFERENCES campaigns(id) ON DELETE SET NULL",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS whatsapp_message_id VARCHAR(200)",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS mode VARCHAR(10) NOT NULL DEFAULT 'demo'",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS status VARCHAR(20) NOT NULL DEFAULT 'sent'",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS error_message TEXT",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS sent_at TIMESTAMP",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS delivered_at TIMESTAMP",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS read_at TIMESTAMP",
        "CREATE INDEX IF NOT EXISTS ix_messages_campaign_id ON messages (campaign_id)",
        "CREATE INDEX IF NOT EXISTS ix_messages_whatsapp_message_id ON messages (whatsapp_message_id)",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_messages_whatsapp_message_id ON messages (whatsapp_message_id) WHERE whatsapp_message_id IS NOT NULL",
        "UPDATE messages SET status = 'received' WHERE sender = 'client' AND status = 'sent'",
        "ALTER TABLE whatsapp_contacts ADD COLUMN IF NOT EXISTS auto_reply BOOLEAN NOT NULL DEFAULT TRUE",
        "ALTER TABLE messages ALTER COLUMN subscriber_id DROP NOT NULL",
        "ALTER TABLE messages ADD COLUMN IF NOT EXISTS contact_id INTEGER REFERENCES whatsapp_contacts(id) ON DELETE SET NULL",
        "CREATE INDEX IF NOT EXISTS ix_messages_contact_id ON messages (contact_id)",
        "ALTER TABLE campaign_recipients ALTER COLUMN subscriber_id DROP NOT NULL",
        "ALTER TABLE campaign_recipients ADD COLUMN IF NOT EXISTS contact_id INTEGER REFERENCES whatsapp_contacts(id) ON DELETE CASCADE",
        "ALTER TABLE campaign_recipients DROP CONSTRAINT IF EXISTS campaign_recipients_campaign_id_subscriber_id_key",
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_campaign_recipients_contact ON campaign_recipients (campaign_id, contact_id) WHERE contact_id IS NOT NULL",
    ]
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement))


def get_db():
    """Ouvre une session PostgreSQL pour une requête, puis la ferme."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
