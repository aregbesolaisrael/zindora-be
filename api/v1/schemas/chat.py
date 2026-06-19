"""
Chat Schemas
File: api/v1/schemas/chat.py
"""

from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class ChatParticipant(BaseModel):
    id: str
    full_name: str
    avatar_url: Optional[str] = None
    
    model_config = ConfigDict(from_attributes=True)


class ChatListingInfo(BaseModel):
    id: str
    title: str
    thumbnail_url: Optional[str] = None
    
    model_config = ConfigDict(from_attributes=True)


class ChatRoomCreate(BaseModel):
    seller_id: str = Field(..., description="ID of the seller to start a chat with")
    listing_id: Optional[str] = Field(None, description="Optional ID of the listing this chat is about")


class ChatRoomRead(BaseModel):
    id: str
    buyer_id: str
    seller_id: str
    listing_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    
    buyer: Optional[ChatParticipant] = None
    seller: Optional[ChatParticipant] = None
    listing: Optional[ChatListingInfo] = None

    model_config = ConfigDict(from_attributes=True)


class ChatMessageCreate(BaseModel):
    content: str = Field(..., description="Content of the message")


class ChatMessageRead(BaseModel):
    id: str
    room_id: str
    sender_id: Optional[str] = None
    content: str
    is_read: bool
    created_at: datetime
    
    model_config = ConfigDict(from_attributes=True)


class ChatMessageList(BaseModel):
    items: List[ChatMessageRead]
    total: int
