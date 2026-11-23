"""SQLAlchemy Model for HelioWise AI Copilot Messages & Conversations"""

from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Index, func
from backend.app.core.database import Base


class AIChatMessage(Base):
    __tablename__ = "ai_chat_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    installation_id = Column(String(50), ForeignKey("installations.installation_id"), nullable=True, index=True)
    role = Column(String(20), nullable=False)  # "user" | "assistant" | "system"
    content = Column(Text, nullable=False)
    timestamp = Column(DateTime, server_default=func.now(), index=True)

    __table_args__ = (
        Index("idx_chat_inst_time", "installation_id", "timestamp"),
    )
