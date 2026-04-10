from pydantic import BaseModel


class InsightsResponse(BaseModel):
    report_id: str
    insights: dict


class StudyPlanResponse(BaseModel):
    report_id: str
    study_plan: dict
