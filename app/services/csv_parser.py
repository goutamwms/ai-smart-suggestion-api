import csv
import io
from uuid import UUID
from pydantic import ValidationError
from app.schemas import StudentRecordCreate


class CSVValidationError(Exception):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("\n".join(errors))


REQUIRED_COLUMNS = {"student_id", "class", "section", "roll_number", "subject", "marks", "assessment_term", "year"}


def validate_csv_headers(headers: list[str]) -> list[str]:
    errors = []
    normalized_headers = {h.strip().lower().replace("-", "_").replace(" ", "_") for h in headers}
    missing = REQUIRED_COLUMNS - normalized_headers
    
    if missing:
        errors.append(f"Missing required columns: {', '.join(sorted(missing))}")
    
    if errors:
        return errors
    return []


def parse_csv_content(content: bytes) -> tuple[list[StudentRecordCreate], list[str]]:
    try:
        decoded = content.decode("utf-8")
        reader = csv.reader(io.StringIO(decoded))
        headers = next(reader)
    except UnicodeDecodeError:
        return [], ["File must be UTF-8 encoded"]
    except StopIteration:
        return [], ["CSV file is empty"]
    
    header_errors = validate_csv_headers(headers)
    if header_errors:
        return [], header_errors
    
    header_map = {h.strip().lower().replace("-", "_").replace(" ", "_"): i for i, h in enumerate(headers)}
    
    records: list[StudentRecordCreate] = []
    errors: list[str] = []
    
    for row_num, row in enumerate(reader, start=2):
        if len(row) < len(headers):
            errors.append(f"Row {row_num}: Incomplete row, expected {len(headers)} columns")
            continue
        
        try:
            data = {
                "student_id": row[header_map["student_id"]].strip(),
                "class": row[header_map["class"]].strip(),
                "section": row[header_map["section"]].strip(),
                "roll_number": row[header_map["roll_number"]].strip(),
                "subject": row[header_map["subject"]].strip(),
                "marks": int(row[header_map["marks"]].strip()),
                "assessment_term": row[header_map["assessment_term"]].strip(),
                "year": int(row[header_map["year"]].strip()),
            }
            
            if not data["student_id"]:
                errors.append(f"Row {row_num}: student_id is required")
                continue
            if not data["subject"]:
                errors.append(f"Row {row_num}: subject is required")
                continue
            
            record = StudentRecordCreate(**data)
            records.append(record)
            
        except ValueError as e:
            errors.append(f"Row {row_num}: Invalid data format - {str(e)}")
        except Exception as e:
            errors.append(f"Row {row_num}: {str(e)}")
    
    return records, errors
