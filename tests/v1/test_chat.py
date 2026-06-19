"""
Chat Tests
File: tests/v1/test_chat.py
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from datetime import timedelta

from api.v1.models.user import User, UserType
from api.v1.models.chat import ChatRoom, ChatMessage
from api.utils.jwt_handler import create_access_token


def create_test_user(db: Session, email: str, role: str = "buyer") -> User:
    user = User(
        email=email,
        full_name=f"Test {role.capitalize()}",
        is_active=True,
        user_type=UserType[role]
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def get_token_headers(user_id: str) -> dict:
    access_token = create_access_token(
        data={"user_id": user_id},
        expires_delta=timedelta(minutes=30)
    )
    return {"Authorization": f"Bearer {access_token}"}


def test_create_chat_room(client: TestClient, session: Session):
    buyer = create_test_user(session, "buyer@example.com", "buyer")
    seller = create_test_user(session, "seller@example.com", "seller")
    
    headers = get_token_headers(buyer.id)
    
    response = client.post(
        "/api/v1/chat/rooms",
        headers=headers,
        json={"seller_id": seller.id}
    )
    
    assert response.status_code == 200
    data = response.json()
    assert data["status_code"] == 200
    
    room_id = data["data"]["id"]
    room = session.query(ChatRoom).filter(ChatRoom.id == room_id).first()
    assert room is not None
    assert room.buyer_id == buyer.id
    assert room.seller_id == seller.id


def test_cannot_chat_with_self(client: TestClient, session: Session):
    buyer = create_test_user(session, "buyer@example.com", "buyer")
    headers = get_token_headers(buyer.id)
    
    response = client.post(
        "/api/v1/chat/rooms",
        headers=headers,
        json={"seller_id": buyer.id}
    )
    assert response.status_code == 400


def test_get_user_rooms(client: TestClient, session: Session):
    buyer = create_test_user(session, "buyer@example.com", "buyer")
    seller = create_test_user(session, "seller@example.com", "seller")
    
    room = ChatRoom(buyer_id=buyer.id, seller_id=seller.id)
    session.add(room)
    session.commit()
    
    headers = get_token_headers(buyer.id)
    response = client.get(
        "/api/v1/chat/rooms",
        headers=headers
    )
    assert response.status_code == 200
    data = response.json()
    assert len(data["data"]) == 1
    assert data["data"][0]["buyer_id"] == buyer.id


def test_get_room_messages(client: TestClient, session: Session):
    buyer = create_test_user(session, "buyer@example.com", "buyer")
    seller = create_test_user(session, "seller@example.com", "seller")
    
    room = ChatRoom(buyer_id=buyer.id, seller_id=seller.id)
    session.add(room)
    session.commit()
    
    msg1 = ChatMessage(room_id=room.id, sender_id=buyer.id, content="Hi")
    msg2 = ChatMessage(room_id=room.id, sender_id=seller.id, content="Hello")
    session.add_all([msg1, msg2])
    session.commit()
    
    headers = get_token_headers(buyer.id)
    response = client.get(
        f"/api/v1/chat/rooms/{room.id}/messages",
        headers=headers
    )
    
    assert response.status_code == 200
    data = response.json()
    assert data["data"]["total"] == 2
    assert len(data["data"]["items"]) == 2
    assert data["data"]["items"][0]["content"] == "Hi"


def test_websocket_chat(client: TestClient, session: Session):
    buyer = create_test_user(session, "buyer@example.com", "buyer")
    seller = create_test_user(session, "seller@example.com", "seller")
    
    room = ChatRoom(buyer_id=buyer.id, seller_id=seller.id)
    session.add(room)
    session.commit()
    session.refresh(room)
    
    access_token = create_access_token(
        data={"user_id": buyer.id},
        expires_delta=timedelta(minutes=30)
    )
    # Establish WebSocket connection
    with client.websocket_connect(f"/api/v1/chat/ws/{room.id}?user_id={buyer.id}&token={access_token}") as websocket:
        websocket.send_json({"content": "WebSocket Hello!"})
        data = websocket.receive_json()
        
        assert data["content"] == "WebSocket Hello!"
        assert data["sender_id"] == buyer.id
        
        # Verify in DB
        messages = session.query(ChatMessage).filter(ChatMessage.room_id == room.id).all()
        assert len(messages) == 1
        assert messages[0].content == "WebSocket Hello!"
