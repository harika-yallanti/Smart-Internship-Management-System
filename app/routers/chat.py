import asyncio

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from fastapi.requests import Request
from fastapi.responses import RedirectResponse
from app.services.template_service import templates
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.database import get_db, SessionLocal
from app.models import (
    User,
    StudentProfile,
    CompanyProfile,
    MentorProfile,
    Internship,
    InternshipApplication,
    MentorAssignment,
    ChatConversation,
    ChatMessage,
    ChatParticipant
)
from app.services.time_service import get_utc_now, format_india_time


router = APIRouter(prefix="/chat", tags=["Chat"])




MAX_MESSAGE_LENGTH = 2000


class ChatConnectionManager:
    def __init__(self):
        self.connections = {}
        self.lock = asyncio.Lock()

    async def connect(self, conversation_id, websocket):
        await websocket.accept()

        async with self.lock:
            self.connections.setdefault(conversation_id, set()).add(websocket)

    async def disconnect(self, conversation_id, websocket):
        async with self.lock:
            connections = self.connections.get(conversation_id)

            if connections:
                connections.discard(websocket)

                if not connections:
                    self.connections.pop(conversation_id, None)

    async def broadcast(self, conversation_id, message):
        async with self.lock:
            connections = list(
                self.connections.get(conversation_id, set())
            )

        disconnected = []

        for websocket in connections:
            try:
                await websocket.send_json(message)
            except Exception:
                disconnected.append(websocket)

        for websocket in disconnected:
            await self.disconnect(conversation_id, websocket)


manager = ChatConnectionManager()


def get_chat_user(request: Request, db: Session):
    user_id = request.session.get("user_id")

    if not user_id:
        return None

    user = db.query(User).filter(
        User.id == user_id,
        User.is_active.is_(True),
        User.role.in_(["student", "mentor", "company"])
    ).first()

    if not user:
        request.session.clear()
        return None

    return user


def can_access_application(db: Session, user: User, application_id: int):
    application = db.query(InternshipApplication).filter(
        InternshipApplication.id == application_id
    ).first()

    if not application:
        return False

    assignment = db.query(MentorAssignment).filter(
        MentorAssignment.application_id == application_id
    ).first()

    if not assignment:
        return False

    if user.role == "student":
        return db.query(StudentProfile.id).filter(
            StudentProfile.id == application.student_id,
            StudentProfile.user_id == user.id
        ).first() is not None

    if user.role == "mentor":
        return db.query(MentorAssignment.id).join(
            MentorProfile,
            MentorProfile.id == MentorAssignment.mentor_id
        ).filter(
            MentorAssignment.application_id == application_id,
            MentorProfile.user_id == user.id
        ).first() is not None

    if user.role == "company":
        return db.query(Internship.id).join(
            CompanyProfile,
            CompanyProfile.id == Internship.company_id
        ).filter(
            Internship.id == application.internship_id,
            CompanyProfile.user_id == user.id
        ).first() is not None

    return False

def has_direct_chat_relationship(
    db: Session,
    user: User,
    other_user: User
):
    if (
        user.id == other_user.id
        or not user.is_active
        or not other_user.is_active
    ):
        return False

    if user.role not in ["student", "mentor", "company"]:
        return False

    if other_user.role not in ["student", "mentor", "company"]:
        return False

    roles = {user.role, other_user.role}

    if roles == {"student", "company"}:
        student = user if user.role == "student" else other_user
        company = user if user.role == "company" else other_user

        return db.query(InternshipApplication.id).join(
            StudentProfile,
            StudentProfile.id == InternshipApplication.student_id
        ).join(
            Internship,
            Internship.id == InternshipApplication.internship_id
        ).join(
            CompanyProfile,
            CompanyProfile.id == Internship.company_id
        ).filter(
            StudentProfile.user_id == student.id,
            CompanyProfile.user_id == company.id,
            InternshipApplication.status.in_(["under_review", "shortlisted", "selected"])
        ).first() is not None

    if roles == {"student", "mentor"}:
        student = user if user.role == "student" else other_user
        mentor = user if user.role == "mentor" else other_user

        return db.query(InternshipApplication.id).join(
            StudentProfile,
            StudentProfile.id == InternshipApplication.student_id
        ).join(
            MentorAssignment,
            MentorAssignment.application_id == InternshipApplication.id
        ).join(
            MentorProfile,
            MentorProfile.id == MentorAssignment.mentor_id
        ).filter(
            StudentProfile.user_id == student.id,
            MentorProfile.user_id == mentor.id,
            InternshipApplication.status.in_(["under_review", "shortlisted", "selected"])
        ).first() is not None

    if roles == {"mentor", "company"}:
        mentor = user if user.role == "mentor" else other_user
        company = user if user.role == "company" else other_user

        return db.query(InternshipApplication.id).join(
            Internship,
            Internship.id == InternshipApplication.internship_id
        ).join(
            CompanyProfile,
            CompanyProfile.id == Internship.company_id
        ).join(
            MentorAssignment,
            MentorAssignment.application_id == InternshipApplication.id
        ).join(
            MentorProfile,
            MentorProfile.id == MentorAssignment.mentor_id
        ).filter(
            CompanyProfile.user_id == company.id,
            MentorProfile.user_id == mentor.id,
            InternshipApplication.status.in_(["under_review", "shortlisted", "selected"])
        ).first() is not None

    return False

def get_direct_chat_contacts(db: Session, user: User):
    users = db.query(User).filter(
        User.is_active.is_(True),
        User.role.in_(["student", "mentor", "company"]),
        User.id != user.id
    ).order_by(
        User.full_name.asc()
    ).all()

    contacts = []

    for other_user in users:
        if not has_direct_chat_relationship(db, user, other_user):
            continue

        display_name = other_user.full_name

        if other_user.role == "company" and other_user.company_profile:
            display_name = other_user.company_profile.company_name

        contacts.append({
            "user": other_user,
            "display_name": display_name,
            "role": other_user.role
        })

    return contacts

def get_accessible_applications(db: Session, user: User):
    query = db.query(InternshipApplication).join(
        MentorAssignment,
        MentorAssignment.application_id == InternshipApplication.id
    ).options(
        joinedload(
            InternshipApplication.student
        ).joinedload(StudentProfile.user),
        joinedload(
            InternshipApplication.internship
        ).joinedload(Internship.company)
    )

    if user.role == "student":
        query = query.join(
            StudentProfile,
            StudentProfile.id == InternshipApplication.student_id
        ).filter(
            StudentProfile.user_id == user.id
        )

    elif user.role == "mentor":
        query = query.join(
            MentorProfile,
            MentorProfile.id == MentorAssignment.mentor_id
        ).filter(
            MentorProfile.user_id == user.id
        )

    elif user.role == "company":
        query = query.join(
            Internship,
            Internship.id == InternshipApplication.internship_id
        ).join(
            CompanyProfile,
            CompanyProfile.id == Internship.company_id
        ).filter(
            CompanyProfile.user_id == user.id
        )

    else:
        return []

    return query.order_by(
        InternshipApplication.applied_at.desc()
    ).all()

def get_or_create_conversation(db: Session, application_id: int):
    conversation = db.query(ChatConversation).filter(
        ChatConversation.application_id == application_id
    ).first()

    if conversation:
        return conversation

    conversation = ChatConversation(
        application_id=application_id
    )

    db.add(conversation)

    try:
        db.commit()
        db.refresh(conversation)
        return conversation

    except IntegrityError:
        db.rollback()

        return db.query(ChatConversation).filter(
            ChatConversation.application_id == application_id
        ).first()

def get_or_create_direct_conversation(
    db: Session,
    user: User,
    other_user: User
):
    pair_key = f"{min(user.id, other_user.id)}:{max(user.id, other_user.id)}"

    conversation = db.query(ChatConversation).filter(
        ChatConversation.conversation_type == "direct",
        ChatConversation.direct_pair_key == pair_key
    ).first()

    if conversation:
        return conversation

    try:
        conversation = ChatConversation(
            conversation_type="direct",
            application_id=None,
            direct_pair_key=pair_key
        )

        db.add(conversation)
        db.flush()

        db.add_all([
            ChatParticipant(
                conversation_id=conversation.id,
                user_id=user.id
            ),
            ChatParticipant(
                conversation_id=conversation.id,
                user_id=other_user.id
            )
        ])

        db.commit()
        db.refresh(conversation)

        return conversation

    except IntegrityError:
        db.rollback()

        return db.query(ChatConversation).filter(
            ChatConversation.conversation_type == "direct",
            ChatConversation.direct_pair_key == pair_key
        ).first()

def can_access_direct_conversation(
    db: Session,
    user: User,
    conversation: ChatConversation
):
    if conversation.conversation_type != "direct":
        return False

    participants = db.query(ChatParticipant).filter(
        ChatParticipant.conversation_id == conversation.id
    ).all()

    if len(participants) != 2:
        return False

    participant_ids = {participant.user_id for participant in participants}

    if user.id not in participant_ids:
        return False

    other_user_id = next(
        participant_id
        for participant_id in participant_ids
        if participant_id != user.id
    )

    other_user = db.query(User).filter(
        User.id == other_user_id,
        User.is_active.is_(True)
    ).first()

    if not other_user:
        return False

    expected_pair_key = (
        f"{min(user.id, other_user.id)}:{max(user.id, other_user.id)}"
    )

    if conversation.direct_pair_key != expected_pair_key:
        return False

    return has_direct_chat_relationship(db, user, other_user)

def get_user_direct_conversations(db: Session, user: User):
    conversations = db.query(ChatConversation).options(
        joinedload(ChatConversation.participants).joinedload(
            ChatParticipant.user
        ),
        joinedload(ChatConversation.messages)
    ).join(
        ChatParticipant,
        ChatParticipant.conversation_id == ChatConversation.id
    ).filter(
        ChatParticipant.user_id == user.id,
        ChatConversation.conversation_type == "direct"
    ).order_by(
        ChatConversation.updated_at.desc()
    ).all()

    direct_conversations = []

    for conversation in conversations:
        if not can_access_direct_conversation(db, user, conversation):
            continue

        other_participant = next(
            (
                participant
                for participant in conversation.participants
                if participant.user_id != user.id
            ),
            None
        )

        if not other_participant or not other_participant.user:
            continue

        other_user = other_participant.user
        display_name = other_user.full_name

        if other_user.role == "company" and other_user.company_profile:
            display_name = other_user.company_profile.company_name

        direct_conversations.append({
            "conversation": conversation,
            "other_user": other_user,
            "display_name": display_name
        })

    return direct_conversations

def get_message_data(message: ChatMessage):
    return {
        "id": message.id,
        "sender_user_id": message.sender_user_id,
        "sender_name": message.sender.full_name,
        "content": message.content,
        "sent_at": format_india_time(message.sent_at),
        "is_read": message.is_read
    }


@router.get("")
def chat_list(
    request: Request,
    db: Session = Depends(get_db)
):
    user = get_chat_user(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    company_profile = None

    if user.role == "company":
        company_profile = db.query(CompanyProfile).filter(
        CompanyProfile.user_id == user.id
    ).first()

    applications = get_accessible_applications(db, user)
    direct_contacts = get_direct_chat_contacts(db, user)
    direct_conversations = get_user_direct_conversations(db, user)

    application_ids = [
        application.id for application in applications
    ]

    conversations = []

    if application_ids:
        conversations = db.query(ChatConversation).options(
            joinedload(ChatConversation.messages)
        ).filter(
            ChatConversation.application_id.in_(application_ids)
        ).order_by(
            ChatConversation.updated_at.desc()
        ).all()

    conversation_map = {
        conversation.application_id: conversation
        for conversation in conversations
    }

    return templates.TemplateResponse(
        request=request,
        name="chat.html",
        context={
            "request": request,
            "user": user,
            "applications": applications,
            "conversation_map": conversation_map,
            "company_profile": company_profile,
            "active_application": None,
            "messages": [],
            "active_conversation": None,
            "direct_contacts": direct_contacts,
            "direct_conversations": direct_conversations,
            "active_direct_conversation": None,
            "direct_recipient": None
        }
    )


@router.get("/{application_id}")
def open_chat(
    application_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    user = get_chat_user(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    company_profile = None

    if user.role == "company":
        company_profile = db.query(CompanyProfile).filter(
        CompanyProfile.user_id == user.id
    ).first()

    if not can_access_application(db, user, application_id):
        return RedirectResponse("/chat?error=access_denied", status_code=303)

    application = db.query(InternshipApplication).options(
        joinedload(
            InternshipApplication.student
        ).joinedload(StudentProfile.user),
        joinedload(
            InternshipApplication.internship
        ).joinedload(Internship.company)
    ).filter(
        InternshipApplication.id == application_id
    ).first()

    if not application:
        return RedirectResponse("/chat", status_code=303)

    conversation = get_or_create_conversation(
        db,
        application_id
    )

    messages = db.query(ChatMessage).options(
        joinedload(ChatMessage.sender)
    ).filter(
        ChatMessage.conversation_id == conversation.id
    ).order_by(
        ChatMessage.sent_at.asc(),
        ChatMessage.id.asc()
    ).all()

    applications = get_accessible_applications(db, user)
    direct_contacts = get_direct_chat_contacts(db, user)
    direct_conversations = get_user_direct_conversations(db, user)

    application_ids = [
        item.id for item in applications
    ]

    conversations = []

    if application_ids:
        conversations = db.query(ChatConversation).filter(
            ChatConversation.application_id.in_(application_ids)
        ).all()

    conversation_map = {
        item.application_id: item
        for item in conversations
    }

    return templates.TemplateResponse(
        request=request,
        name="chat.html",
        context={
            "request": request,
            "user": user,
            "applications": applications,
            "conversation_map": conversation_map,
            "active_application": application,
            "active_conversation": conversation,
            "company_profile": company_profile,
            "direct_contacts": direct_contacts,
            "direct_conversations": direct_conversations,
            "active_direct_conversation": None,
            "direct_recipient": None,
            "messages": messages
        }
    )

@router.post("/direct/{recipient_user_id}")
def start_direct_chat(
    recipient_user_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    user = get_chat_user(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    other_user = db.query(User).filter(
        User.id == recipient_user_id,
        User.is_active.is_(True),
        User.role.in_(["student", "mentor", "company"])
    ).first()

    if not other_user or not has_direct_chat_relationship(
        db,
        user,
        other_user
    ):
        return RedirectResponse("/chat?error=access_denied", status_code=303)

    conversation = get_or_create_direct_conversation(
        db,
        user,
        other_user
    )

    if not conversation:
        return RedirectResponse("/chat?error=chat_unavailable", status_code=303)

    return RedirectResponse(
        f"/chat/direct/conversation/{conversation.id}",
        status_code=303
    )


@router.get("/direct/conversation/{conversation_id}")
def open_direct_chat(
    conversation_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    user = get_chat_user(request, db)

    if not user:
        return RedirectResponse("/login", status_code=303)

    company_profile = None

    if user.role == "company":
        company_profile = db.query(CompanyProfile).filter(
            CompanyProfile.user_id == user.id
        ).first()

    conversation = db.query(ChatConversation).options(
        joinedload(ChatConversation.participants).joinedload(
            ChatParticipant.user
        )
    ).filter(
        ChatConversation.id == conversation_id,
        ChatConversation.conversation_type == "direct"
    ).first()

    if not conversation or not can_access_direct_conversation(
        db,
        user,
        conversation
    ):
        return RedirectResponse("/chat?error=access_denied", status_code=303)

    direct_recipient = next(
        participant.user
        for participant in conversation.participants
        if participant.user_id != user.id
    )

    recipient_display_name = direct_recipient.full_name

    if direct_recipient.role == "company" and direct_recipient.company_profile:
        recipient_display_name = direct_recipient.company_profile.company_name

    messages = db.query(ChatMessage).options(
        joinedload(ChatMessage.sender)
    ).filter(
        ChatMessage.conversation_id == conversation.id
    ).order_by(
        ChatMessage.sent_at.asc(),
        ChatMessage.id.asc()
    ).all()

    applications = get_accessible_applications(db, user)
    direct_contacts = get_direct_chat_contacts(db, user)
    direct_conversations = get_user_direct_conversations(db, user)

    application_ids = [
        application.id for application in applications
    ]

    conversations = []

    if application_ids:
        conversations = db.query(ChatConversation).filter(
            ChatConversation.application_id.in_(application_ids)
        ).all()

    conversation_map = {
        item.application_id: item
        for item in conversations
    }

    return templates.TemplateResponse(
        request=request,
        name="chat.html",
        context={
            "request": request,
            "user": user,
            "applications": applications,
            "conversation_map": conversation_map,
            "active_application": None,
            "active_conversation": conversation,
            "active_direct_conversation": conversation,
            "direct_recipient": {
                "user": direct_recipient,
                "display_name": recipient_display_name,
                "role": direct_recipient.role
            },
            "company_profile": company_profile,
            "direct_contacts": direct_contacts,
            "direct_conversations": direct_conversations,
            "messages": messages
        }
    )

@router.websocket("/ws/{conversation_id}")
async def chat_websocket(
    websocket: WebSocket,
    conversation_id: int
):
    db = SessionLocal()

    try:
        user_id = websocket.session.get("user_id")

        if not user_id:
            await websocket.close(code=1008)
            return

        user = db.query(User).filter(
            User.id == user_id,
            User.is_active.is_(True),
            User.role.in_(["student", "mentor", "company"])
        ).first()

        if not user:
            await websocket.close(code=1008)
            return

        conversation = db.query(ChatConversation).filter(
            ChatConversation.id == conversation_id
        ).first()

        if not conversation:
            await websocket.close(code=1008)
            return

        if conversation.conversation_type == "group":
            has_access = (
                conversation.application_id is not None
                and can_access_application(
                    db,
                    user,
                    conversation.application_id
                )
            )
        elif conversation.conversation_type == "direct":
            has_access = can_access_direct_conversation(
                db,
                user,
                conversation
            )
        else:
            has_access = False
        if not has_access:
            await websocket.close(code=1008)
            return

        await manager.connect(conversation_id, websocket)

        try:
            while True:
                try:
                    data = await websocket.receive_json()
                except ValueError:
                    await websocket.send_json({
                        "type": "error",
                        "message": "Invalid message format."
                    })
                    continue

                if not isinstance(data, dict):
                    continue

                if data.get("type") != "message":
                    continue

                content = data.get("content")

                if not isinstance(content, str):
                    continue

                content = content.strip()

                if not content:
                    continue

                if len(content) > MAX_MESSAGE_LENGTH:
                    await websocket.send_json({
                        "type": "error",
                        "message": "Messages cannot exceed 2000 characters."
                    })
                    continue

                message = ChatMessage(
                    conversation_id=conversation_id,
                    sender_user_id=user.id,
                    content=content
                )

                db.add(message)
                conversation.updated_at = get_utc_now()

                try:
                    db.commit()
                    db.refresh(message)
                    db.refresh(message.sender)

                except Exception:
                    db.rollback()

                    await websocket.send_json({
                        "type": "error",
                        "message": "Message could not be sent. Please try again."
                    })
                    continue

                await manager.broadcast(
                    conversation_id,
                    {
                        "type": "message",
                        "message": get_message_data(message)
                    }
                )

        finally:
            await manager.disconnect(conversation_id, websocket)

    except WebSocketDisconnect:
        pass

    finally:
        db.close()
