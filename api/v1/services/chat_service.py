"""
Chat Service
File: api/v1/services/chat_service.py
"""

from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import or_, desc

from api.v1.models.chat import ChatRoom, ChatMessage
from api.v1.schemas.chat import ChatRoomCreate
from api.v1.models.user import User


class ChatService:
    @staticmethod
    def get_or_create_room(db: Session, current_user: User, request: ChatRoomCreate) -> ChatRoom:
        # Prevent chatting with self
        if current_user.id == request.seller_id:
            raise HTTPException(status_code=400, detail="Cannot create a chat room with yourself")

        # Check if seller exists
        seller = db.query(User).filter(User.id == request.seller_id).first()
        if not seller:
            raise HTTPException(status_code=404, detail="Seller not found")

        # Check if room already exists
        query = db.query(ChatRoom).filter(
            ChatRoom.buyer_id == current_user.id,
            ChatRoom.seller_id == request.seller_id
        )
        
        if request.listing_id:
            query = query.filter(ChatRoom.listing_id == request.listing_id)
        else:
            query = query.filter(ChatRoom.listing_id.is_(None))
            
        existing_room = query.first()
        if existing_room:
            return existing_room

        # Create new room
        new_room = ChatRoom(
            buyer_id=current_user.id,
            seller_id=request.seller_id,
            listing_id=request.listing_id
        )
        db.add(new_room)
        db.commit()
        db.refresh(new_room)
        return new_room

    @staticmethod
    def get_user_rooms(db: Session, user_id: str) -> list[ChatRoom]:
        rooms = db.query(ChatRoom).filter(
            or_(
                ChatRoom.buyer_id == user_id,
                ChatRoom.seller_id == user_id
            )
        ).order_by(desc(ChatRoom.updated_at)).all()
        return rooms

    @staticmethod
    def get_room_messages(db: Session, room_id: str, user_id: str, skip: int = 0, limit: int = 50):
        # Verify access
        room = db.query(ChatRoom).filter(ChatRoom.id == room_id).first()
        if not room:
            raise HTTPException(status_code=404, detail="Chat room not found")
            
        if room.buyer_id != user_id and room.seller_id != user_id:
            raise HTTPException(status_code=403, detail="Not authorized to view these messages")

        messages = db.query(ChatMessage).filter(
            ChatMessage.room_id == room_id
        ).order_by(ChatMessage.created_at).offset(skip).limit(limit).all()
        
        total = db.query(ChatMessage).filter(ChatMessage.room_id == room_id).count()
        return messages, total

    @staticmethod
    def save_message(db: Session, room_id: str, sender_id: str, content: str) -> ChatMessage:
        room = db.query(ChatRoom).filter(ChatRoom.id == room_id).first()
        if not room:
            raise ValueError("Chat room not found")
            
        if room.buyer_id != sender_id and room.seller_id != sender_id:
            raise ValueError("Sender is not part of this chat room")

        message = ChatMessage(
            room_id=room_id,
            sender_id=sender_id,
            content=content
        )
        db.add(message)
        
        # Touch room to update its updated_at timestamp
        room.updated_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(message)
        return message

    @staticmethod
    def mark_messages_read(db: Session, room_id: str, current_user_id: str):
        room = db.query(ChatRoom).filter(ChatRoom.id == room_id).first()
        if not room:
            raise HTTPException(status_code=404, detail="Chat room not found")
            
        if room.buyer_id != current_user_id and room.seller_id != current_user_id:
            raise HTTPException(status_code=403, detail="Not authorized to modify these messages")

        # Mark all messages where sender is NOT the current user as read
        db.query(ChatMessage).filter(
            ChatMessage.room_id == room_id,
            ChatMessage.sender_id != current_user_id,
            ChatMessage.is_read == False
        ).update({"is_read": True})
        
        db.commit()
