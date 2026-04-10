import json
import re
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy.orm import Session, selectinload
from app.database import get_db
from app.models import User, Report, ReportStatus
from app.core.dependencies import get_current_user
from app.services.llm_service import generate_insights, generate_study_plan
import io

router = APIRouter(prefix="/api/insights", tags=["insights"])


def safe_parse_json(data: str) -> dict | None:
    if not data:
        return None
    try:
        return json.loads(data)
    except json.JSONDecodeError:
        try:
            data = data.replace("'", '"')
            return json.loads(data)
        except json.JSONDecodeError:
            try:
                match = re.search(r"\{[\s\S]*\}", data)
                if match:
                    return json.loads(match.group())
            except json.JSONDecodeError:
                pass
    return None


@router.get("/{report_id}")
def get_insights(
    report_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    report = db.query(Report).options(
        selectinload(Report.records)
    ).filter(
        Report.id == report_id, Report.user_id == current_user.id
    ).first()
    
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found"
        )
    
    if report.status != ReportStatus.COMPLETED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Report is still processing"
        )
    
    if report.insights:
        parsed = safe_parse_json(report.insights)
        if parsed:
            return {"report_id": str(report_id), "insights": parsed}
    
    marks_data = [
        {
            "subject": r.subject,
            "marks": r.marks,
            "assessment_term": r.assessment_term,
            "year": r.year,
        }
        for r in report.records
    ]
    
    insights = generate_insights(marks_data)
    
    if insights:
        report.insights = json.dumps(insights)
        db.commit()
    
    return {"report_id": str(report_id), "insights": insights}


@router.post("/{report_id}/study-plan")
def create_study_plan(
    report_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    report = db.query(Report).options(
        selectinload(Report.records)
    ).filter(
        Report.id == report_id, Report.user_id == current_user.id
    ).first()
    
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found"
        )
    
    if report.status != ReportStatus.COMPLETED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Report is still processing"
        )
    
    marks_data = [
        {
            "subject": r.subject,
            "marks": r.marks,
            "assessment_term": r.assessment_term,
            "year": r.year,
        }
        for r in report.records
    ]
    
    weak_subjects = []
    if report.insights:
        parsed = safe_parse_json(report.insights)
        if parsed:
            weak_subjects = parsed.get("weakest_subjects", [])
    
    study_plan = generate_study_plan(marks_data, weak_subjects)
    
    if study_plan:
        report.study_plan = json.dumps(study_plan)
        db.commit()
    
    return {"report_id": str(report_id), "study_plan": study_plan}


@router.get("/{report_id}/pdf")
def download_insights_pdf(
    report_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        report = db.query(Report).options(
            selectinload(Report.records)
        ).filter(
            Report.id == report_id, Report.user_id == current_user.id
        ).first()
        
        if not report:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Report not found"
            )
        
        if not report.insights:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No insights available. Please wait for processing to complete."
            )
        
        from reportlab.lib.pagesizes import letter
        from reportlab.lib import colors
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=30, leftMargin=30, topMargin=30, bottomMargin=30)
        elements = []
        styles = getSampleStyleSheet()
        
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            spaceAfter=20,
            textColor=colors.HexColor('#1e40af'),
        )
        
        heading2_style = ParagraphStyle(
            'Heading2Style',
            parent=styles['Heading2'],
            fontSize=14,
            spaceBefore=15,
            spaceAfter=10,
            textColor=colors.HexColor('#1e40af'),
        )
        
        elements.append(Paragraph("AI Performance Insights Report", title_style))
        elements.append(Paragraph(f"Generated: {report.uploaded_at.strftime('%Y-%m-%d %H:%M')}", styles['Normal']))
        elements.append(Paragraph(f"Source: {report.filename}", styles['Normal']))
        elements.append(Spacer(1, 20))
        
        insights = safe_parse_json(report.insights)
        
        if insights:
            elements.append(Paragraph("Performance Summary", heading2_style))
            elements.append(Paragraph(f"<b>Performance Score:</b> {insights.get('performance_score', 'N/A')}/100", styles['Normal']))
            elements.append(Spacer(1, 10))
            
            if insights.get('overall_analysis'):
                elements.append(Paragraph(f"<b>Analysis:</b> {insights.get('overall_analysis')}", styles['Normal']))
                elements.append(Spacer(1, 15))
            
            if insights.get('strongest_subjects'):
                elements.append(Paragraph("Strongest Subjects", heading2_style))
                for subject in insights['strongest_subjects']:
                    elements.append(Paragraph(f"• {subject}", styles['Normal']))
                elements.append(Spacer(1, 10))
            
            if insights.get('weakest_subjects'):
                elements.append(Paragraph("Weakest Subjects", heading2_style))
                for subject in insights['weakest_subjects']:
                    elements.append(Paragraph(f"• {subject}", styles['Normal']))
                elements.append(Spacer(1, 10))
            
            if insights.get('recommendations'):
                elements.append(Paragraph("Recommendations", heading2_style))
                for rec in insights['recommendations']:
                    elements.append(Paragraph(f"• {rec}", styles['Normal']))
                elements.append(Spacer(1, 10))
            
            if insights.get('resources'):
                elements.append(Paragraph("Learning Resources", heading2_style))
                for subject, resources in insights.get('resources', {}).items():
                    elements.append(Paragraph(f"<b>{subject}:</b>", styles['Normal']))
                    for resource in resources:
                        elements.append(Paragraph(f"  • {resource}", styles['Normal']))
                elements.append(Spacer(1, 10))
        else:
            elements.append(Paragraph("Insights data is not available in the expected format.", styles['Normal']))
        
        if report.study_plan:
            study_plan = safe_parse_json(report.study_plan)
            if study_plan:
                elements.append(Spacer(1, 20))
                elements.append(Paragraph("Study Plan", heading2_style))
                if study_plan.get('study_plan'):
                    elements.append(Paragraph(study_plan.get('study_plan'), styles['Normal']))
                    elements.append(Spacer(1, 10))
                
                if study_plan.get('weekly_schedule'):
                    elements.append(Paragraph("Weekly Schedule", styles['Heading3']))
                    for day, tasks in study_plan.get('weekly_schedule', {}).items():
                        task_list = ", ".join(tasks) if isinstance(tasks, list) else str(tasks)
                        elements.append(Paragraph(f"<b>{day.capitalize()}:</b> {task_list}", styles['Normal']))
                
                if study_plan.get('subject_breakdown'):
                    elements.append(Spacer(1, 10))
                    elements.append(Paragraph("Subject Tips", styles['Heading3']))
                    for subject, tips in study_plan.get('subject_breakdown', {}).items():
                        elements.append(Paragraph(f"<b>{subject}:</b> {tips}", styles['Normal']))
        
        doc.build(elements)
        buffer.seek(0)
        
        return Response(
            content=buffer.getvalue(),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="insights_{report.filename.replace(".csv", ".pdf")}"'},
        )
    except HTTPException:
        raise
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"PDF generation failed: {str(e)}")
