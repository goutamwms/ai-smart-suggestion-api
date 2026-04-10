from pydantic import BaseModel, Field, ConfigDict


class StudentRecordCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    
    student_id: str = Field(..., min_length=1, max_length=100)
    student_class: str = Field(..., min_length=1, max_length=50, alias="class")
    section: str = Field(..., min_length=1, max_length=50)
    roll_number: str = Field(..., min_length=1, max_length=50)
    subject: str = Field(..., min_length=1, max_length=100)
    marks: int = Field(..., ge=0, le=100)
    assessment_term: str = Field(..., min_length=1, max_length=100)
    year: int = Field(..., ge=2000, le=2100)


class StudentRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: str
    student_id: str
    student_class: str
    section: str
    roll_number: str
    subject: str
    marks: int
    assessment_term: str
    year: int
