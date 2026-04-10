from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field, ConfigDict


class ReportStatusEnum(str, Enum):
    UPLOADED = "UPLOADED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ReportCreate(BaseModel):
    pass


class ReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: str
    filename: str
    status: ReportStatusEnum
    uploaded_at: datetime
    error_message: str | None = None
    processed: int | None = None


class ReportListResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: str
    filename: str
    status: ReportStatusEnum
    uploaded_at: datetime
    record_count: int = 0
    processed: int | None = None


class ReportDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: str
    filename: str
    status: ReportStatusEnum
    uploaded_at: datetime
    error_message: str | None = None
    records: list["StudentRecordResponse"]
    insights: str | None = None
    study_plan: str | None = None
    processed: int | None = None


from app.schemas.student_record import StudentRecordResponse

ReportDetailResponse.model_rebuild()
