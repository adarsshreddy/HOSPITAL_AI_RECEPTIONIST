from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database.connection import get_db
from schemas import HospitalInfoResponse
import crud


router = APIRouter(
    prefix="/hospital-info",
    tags=["Hospital Information"]
)


@router.get("/", response_model=list[HospitalInfoResponse])
def get_hospital_information(
    department: str | None = None,
    db: Session = Depends(get_db)
):
    if department:
        return crud.get_hospital_information_by_department(db, department)
    return crud.get_all_hospital_information(db)
