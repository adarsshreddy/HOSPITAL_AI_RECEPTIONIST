from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database.connection import get_db
from schemas import ConversationResponse
import crud

router = APIRouter(
    prefix="/conversations",
    tags=["Conversations"]
)


# Get all conversations
@router.get("/", response_model=list[ConversationResponse])
def get_conversations(db: Session = Depends(get_db)):
    return crud.get_all_conversations(db)


# Get conversations by patient ID
@router.get("/patient/{patient_id}", response_model=list[ConversationResponse])
def get_conversations_by_patient(
    patient_id: int,
    db: Session = Depends(get_db)
):
    patient = crud.get_patient(db, patient_id)

    if not patient:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    return crud.get_patient_conversations(db, patient_id)


# Get conversation by conversation ID
@router.get("/{conversation_id}", response_model=ConversationResponse)
def get_conversation_by_id(
    conversation_id: int,
    db: Session = Depends(get_db)
):
    conversation = crud.get_conversation(db, conversation_id)

    if not conversation:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    return conversation