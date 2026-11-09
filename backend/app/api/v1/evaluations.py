from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.evaluation.engine import EvaluationEngine
from app.schemas.evaluation import EvaluationRequest, EvaluationResponse

router = APIRouter(tags=["Evaluation"])

@router.post("/evaluations", response_model=EvaluationResponse, status_code=status.HTTP_201_CREATED)
def evaluate_generated_answer(request: EvaluationRequest, db: Session = Depends(get_db)):
    engine = EvaluationEngine(db)
    try:
        res = engine.evaluate_answer(
            answer_id=request.answer_id,
            reference_answer=request.reference_answer,
            reference_contexts=request.reference_contexts,
        )
        return res
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Evaluation failed: {str(e)}")

@router.get("/evaluations/{evaluation_id}", response_model=EvaluationResponse)
def get_evaluation(evaluation_id: str, db: Session = Depends(get_db)):
    engine = EvaluationEngine(db)
    res = engine.get_evaluation(evaluation_id)
    if not res:
        raise HTTPException(status_code=404, detail="Evaluation not found.")
    return res

@router.get("/answers/{answer_id}/evaluation", response_model=EvaluationResponse)
def get_evaluation_for_answer(answer_id: str, db: Session = Depends(get_db)):
    engine = EvaluationEngine(db)
    res = engine.get_evaluation_for_answer(answer_id)
    if not res:
        raise HTTPException(status_code=404, detail=f"No evaluation found for answer '{answer_id}'.")
    return res
