from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, ConfigDict, model_validator


class UserCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    
    name: str = Field(..., min_length=1, max_length=255)
    email: EmailStr
    password: str = Field(..., min_length=6)
    student_class: str = Field(..., min_length=1, max_length=50, alias="class")
    roll_number: str = Field(..., min_length=1, max_length=50)
    section: str = Field(..., min_length=1, max_length=50)
    school_unique_id: str = Field(..., min_length=1, max_length=100)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
    
    id: str
    name: str
    email: str
    student_class: str = Field(..., alias="class")
    roll_number: str
    section: str
    student_id: int
    school_unique_id: str = ""
    created_at: datetime
    
    @model_validator(mode='before')
    @classmethod
    def fetch_school_unique_id(cls, data):
        if hasattr(data, 'student') and data.student:
            data.school_unique_id = data.student.school_unique_id
        return data


class UserUpdate(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    
    name: str | None = Field(None, min_length=1, max_length=255)
    student_class: str | None = Field(None, min_length=1, max_length=50, alias="class")
    roll_number: str | None = Field(None, min_length=1, max_length=50)
    section: str | None = Field(None, min_length=1, max_length=50)
