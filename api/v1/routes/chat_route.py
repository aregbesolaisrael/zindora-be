"""
Chat Routes
File: api/v1/routes/chat_route.py
"""

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status, HTTPException
from sqlalchemy.orm import Session
from typing import Dict, List

from api.db.database import get_db
from api.utils.jwt_handler import get_current_active_user, verify_token
from api.utils.success_response import success_response
from api.v1.schemas.chat import ChatRoomCreate, ChatRoomRead, ChatMessageRead
from api.v1.services.chat_service import ChatService
from api.v1.models.user import User
from api.v1.models.chat import ChatRoom

chat = APIRouter(prefix="/chat", tags=["Chat"])


class ConnectionManager:
    def __init__(self):
        # Maps user_id to a list of their active WebSocket connections
        self.active_connections: Dict[str, List[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, user_id: str):
        await websocket.accept()
        if user_id not in self.active_connections:
            self.active_connections[user_id] = []
        self.active_connections[user_id].append(websocket)

    def disconnect(self, websocket: WebSocket, user_id: str):
        if user_id in self.active_connections:
            if websocket in self.active_connections[user_id]:
                self.active_connections[user_id].remove(websocket)
            if not self.active_connections[user_id]:
                del self.active_connections[user_id]

    async def send_personal_message(self, message: dict, user_id: str):
        if user_id in self.active_connections:
            for connection in self.active_connections[user_id]:
                await connection.send_json(message)


manager = ConnectionManager()


@chat.post("/rooms", status_code=status.HTTP_200_OK, response_model=None)
def create_or_get_room(
    request: ChatRoomCreate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    room = ChatService.get_or_create_room(db, current_user, request)
    return success_response(
        status_code=status.HTTP_200_OK,
        message="Chat room retrieved.",
        data=ChatRoomRead.model_validate(room).model_dump()
    )


@chat.get("/rooms", status_code=status.HTTP_200_OK, response_model=None)
def get_user_rooms(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    rooms = ChatService.get_user_rooms(db, current_user.id)
    return success_response(
        status_code=status.HTTP_200_OK,
        message="Chat rooms retrieved.",
        data=[ChatRoomRead.model_validate(r).model_dump() for r in rooms]
    )


@chat.get("/rooms/{room_id}/messages", status_code=status.HTTP_200_OK, response_model=None)
def get_room_messages(
    room_id: str,
    skip: int = 0,
    limit: int = 50,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    messages, total = ChatService.get_room_messages(db, room_id, current_user.id, skip, limit)
    return success_response(
        status_code=status.HTTP_200_OK,
        message="Messages retrieved.",
        data={
            "items": [ChatMessageRead.model_validate(m).model_dump() for m in messages],
            "total": total
        }
    )


@chat.post("/rooms/{room_id}/read", status_code=status.HTTP_200_OK)
def mark_messages_read(
    room_id: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    ChatService.mark_messages_read(db, room_id, current_user.id)
    return success_response(
        status_code=status.HTTP_200_OK,
        message="Messages marked as read."
    )


@chat.websocket("/ws/{room_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    room_id: str,
    token: str = None,
    user_id: str = None,
    db: Session = Depends(get_db)
):
    """
    WebSocket endpoint for real-time messaging.
    Validates the user via the `token` query parameter.
    """
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
        
    try:
        payload = verify_token(token)
        token_user_id = payload.get("user_id")
        if not token_user_id:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
            
        if user_id and token_user_id != user_id:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
            
        auth_user_id = token_user_id
    except HTTPException:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await manager.connect(websocket, auth_user_id)
    try:
        while True:
            data = await websocket.receive_json()
            
            message = ChatService.save_message(
                db=db,
                room_id=room_id,
                sender_id=auth_user_id,
                content=data.get("content", "")
            )
            
            room = db.query(ChatRoom).filter(ChatRoom.id == room_id).first()
            if room:
                msg_dict = {
                    "id": message.id,
                    "room_id": message.room_id,
                    "sender_id": message.sender_id,
                    "content": message.content,
                    "is_read": message.is_read,
                    "created_at": message.created_at.isoformat()
                }
                # Broadcast to both participants
                await manager.send_personal_message(msg_dict, room.buyer_id)
                if room.buyer_id != room.seller_id:
                    await manager.send_personal_message(msg_dict, room.seller_id)
                    
    except WebSocketDisconnect:
        manager.disconnect(websocket, auth_user_id)
