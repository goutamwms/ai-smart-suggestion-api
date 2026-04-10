import os
import uuid
import traceback
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, BackgroundTasks
from fastapi.responses import Response
from sqlalchemy.orm import Session
from sqlalchemy import func
from sqlalchemy.orm import selectinload
from app.database import get_db, SessionLocal
from app.models import User, Report, ReportStatus, StudentRecord, Student
from app.schemas import ReportResponse, ReportListResponse, ReportDetailResponse, ReportStatusEnum
from app.core.dependencies import get_current_user
from app.services.csv_parser import parse_csv_content
from app.services.llm_service import generate_insights
from app.config import get_settings
import io

router = APIRouter(prefix="/api/reports", tags=["reports"])
settings = get_settings()


def process_csv(report_id: str, file_path: str, user_id: str, user_student_id: int):
    print(f"Processing CSV: {report_id}")
    db = SessionLocal()
    try:
        with open(file_path, "rb") as f:
            content = f.read()
        print(f"Read {len(content)} bytes from file")
        
        records, errors = parse_csv_content(content)
        print(f"Parsed {len(records)} records, {len(errors)} errors")
        
        report = db.query(Report).filter(Report.id == report_id).first()
        
        if errors and not records:
            report.status = ReportStatus.FAILED.value
            report.error_message = "\n".join(errors)
            db.commit()
            return
        
        csv_student_ids = set()
        for record in records:
            csv_student_ids.add(record.student_id)
        
        student = db.query(Student).filter(Student.id == user_student_id).first()
        if not student:
            report.status = ReportStatus.FAILED.value
            report.error_message = "User student record not found"
            db.commit()
            return
        
        user_school_unique_ids = {student.school_unique_id}
        matching_school_ids = csv_student_ids & user_school_unique_ids
        
        if not matching_school_ids:
            report.status = ReportStatus.FAILED.value
            report.error_message = f"No matching records found. CSV student_ids must match your School Unique ID ({student.school_unique_id})"
            db.commit()
            return
        
        matching_student_id = list(matching_school_ids)[0]
        
        if report:
            report.status = ReportStatus.PROCESSING.value
            db.commit()
        
        processed_count = 0
        for record_data in records:
            if record_data.student_id == matching_student_id:
                record = StudentRecord(
                    report_id=report_id,
                    user_id=user_id,
                    student_id=record_data.student_id,
                    student_class=record_data.student_class,
                    section=record_data.section,
                    roll_number=record_data.roll_number,
                    subject=record_data.subject,
                    marks=record_data.marks,
                    assessment_term=record_data.assessment_term,
                    year=record_data.year,
                )
                db.add(record)
                processed_count += 1
        
        db.commit()
        report.processed = processed_count
        
        db_records = db.query(StudentRecord).filter(StudentRecord.report_id == report_id).all()
        marks_data = [
            {
                "subject": r.subject,
                "marks": r.marks,
                "assessment_term": r.assessment_term,
                "year": r.year,
            }
            for r in db_records
        ]
        
        try:
            insights = generate_insights(marks_data)
            print(f"Generated insights: {insights}")
            if insights:
                report.insights = str(insights)
        except Exception as e:
            print(f"LLM Error: {e}")
            traceback.print_exc()
        
        report.status = ReportStatus.COMPLETED.value
        db.commit()
        print("CSV processing complete")
        
    except Exception as e:
        traceback.print_exc()
        try:
            report = db.query(Report).filter(Report.id == report_id).first()
            if report:
                report.status = ReportStatus.FAILED.value
                report.error_message = str(e)
                db.commit()
        except Exception:
            pass
    finally:
        db.close()


@router.post("/upload", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
async def upload_report(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    print(f"Uploading file: {file.filename}")
    
    if not file.filename.endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only CSV files are allowed"
        )
    
    student = db.query(Student).filter(Student.id == current_user.student_id).first()
    if not student:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Student record not found"
        )
    
    filename = f"{uuid.uuid4()}_{file.filename}"
    file_path = os.path.join(settings.UPLOAD_DIR, filename)
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    
    content = await file.read()
    print(f"Read {len(content)} bytes from upload")
    
    with open(file_path, "wb") as f:
        f.write(content)
    
    report = Report(
        user_id=current_user.id,
        filename=file.filename,
        file_path=file_path,
        status=ReportStatus.UPLOADED.value,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    
    background_tasks.add_task(
        process_csv, report.id, file_path, current_user.id, current_user.student_id
    )
    
    return report


@router.get("", response_model=list[ReportListResponse])
def list_reports(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    results = db.query(
        Report, func.count(StudentRecord.id).label("record_count")
    ).outerjoin(
        StudentRecord, Report.id == StudentRecord.report_id
    ).filter(
        Report.user_id == current_user.id
    ).group_by(
        Report.id
    ).order_by(
        Report.uploaded_at.desc()
    ).all()
    
    return [
        ReportListResponse(
            id=report.id,
            filename=report.filename,
            status=ReportStatusEnum(report.status),
            uploaded_at=report.uploaded_at,
            record_count=count,
            processed=report.processed,
        )
        for report, count in results
    ]


@router.get("/{report_id}", response_model=ReportDetailResponse)
def get_report(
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
    
    return ReportDetailResponse(
        id=report.id,
        filename=report.filename,
        status=ReportStatusEnum(report.status),
        uploaded_at=report.uploaded_at,
        error_message=report.error_message,
        records=[
            {
                "id": r.id,
                "student_id": r.student_id,
                "student_class": r.student_class,
                "section": r.section,
                "roll_number": r.roll_number,
                "subject": r.subject,
                "marks": r.marks,
                "assessment_term": r.assessment_term,
                "year": r.year,
            }
            for r in report.records
        ],
        insights=report.insights,
        study_plan=report.study_plan,
        processed=report.processed,
    )


@router.get("/{report_id}/pdf")
def download_pdf(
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
        
        from reportlab.lib.pagesizes import letter
        from reportlab.lib import colors
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        elements = []
        styles = getSampleStyleSheet()
        
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=18,
            spaceAfter=30,
        )
        
        elements.append(Paragraph("Student Performance Report", title_style))
        elements.append(Paragraph(f"File: {report.filename}", styles['Normal']))
        elements.append(Paragraph(f"Generated: {report.uploaded_at.strftime('%Y-%m-%d %H:%M')}", styles['Normal']))
        elements.append(Spacer(1, 20))
        
        if report.insights:
            try:
                import json
                insights_data = json.loads(report.insights)
                elements.append(Paragraph("Performance Summary", styles['Heading2']))
                elements.append(Paragraph(f"Performance Score: {insights_data.get('performance_score', 'N/A')}/100", styles['Normal']))
                elements.append(Paragraph(f"Analysis: {insights_data.get('overall_analysis', 'N/A')}", styles['Normal']))
                elements.append(Spacer(1, 20))
            except (json.JSONDecodeError, TypeError):
                pass
        
        table_data = [["Subject", "Marks", "Term", "Year"]]
        for record in report.records:
            table_data.append([record.subject, str(record.marks), record.assessment_term, str(record.year)])
        
        table = Table(table_data, colWidths=[200, 80, 120, 80])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ]))
        
        elements.append(Paragraph("Student Records", styles['Heading2']))
        elements.append(table)
        
        doc.build(elements)
        buffer.seek(0)
        
        return Response(
            content=buffer.getvalue(),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{report.filename.replace(".csv", ".pdf")}"'},
        )
    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"PDF generation failed: {str(e)}")
