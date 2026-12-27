"""Ask the Match AI question-answering route."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.match import Match
from app.models.user import User
from app.services.match_qa import answer_match_question

router = APIRouter(prefix="/matches", tags=["ai"])


class AskRequest(BaseModel):
    """Exact Accio contract: {"question": "Who scored the most runs?"}."""

    question: str = Field(..., min_length=1, max_length=500)


class AskResponse(BaseModel):
    """Exact Accio contract: {"answer": "..."}."""

    answer: str


@router.post("/{match_id}/ask", response_model=AskResponse)
async def ask_the_match(
    match_id: str,
    payload: AskRequest,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AskResponse:
    """Answer a question strictly from persisted match data."""
    match = db.get(Match, match_id)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match '{match_id}' not found",
        )

    cleaned = payload.question.strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Question cannot be empty.",
        )

    result = await answer_match_question(db, match, cleaned)
    return AskResponse(answer=result["answer"])
