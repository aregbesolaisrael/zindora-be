"""
Chat Models
File: api/v1/models/chat.py
"""

from sqlalchemy import Column, String, Text, Boolean, ForeignKey
from sqlalchemy.orm import relationship

from api.v1.models.base_model import BaseTableModel


class ChatRoom(BaseTableModel):
    __tablename__ = "chat_rooms"

    buyer_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    seller_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    listing_id = Column(String, ForeignKey("listings.id", ondelete="SET NULL"), index=True, nullable=True)

    # Relationships
    buyer = relationship("User", foreign_keys=[buyer_id], back_populates="buyer_chat_rooms")
    seller = relationship("User", foreign_keys=[seller_id], back_populates="seller_chat_rooms")
    listing = relationship("Listing", back_populates="chat_rooms")
    messages = relationship(
        "ChatMessage",
        back_populates="room",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at"
    )


class ChatMessage(BaseTableModel):
    __tablename__ = "chat_messages"

    room_id = Column(String, ForeignKey("chat_rooms.id", ondelete="CASCADE"), index=True, nullable=False)
    sender_id = Column(String, ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    content = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False, nullable=False)

    # Relationships
    room = relationship("ChatRoom", back_populates="messages")
    sender = relationship("User", back_populates="sent_messages")
