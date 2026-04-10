import json
import re
import requests
from app.config import get_settings

settings = get_settings()

SYSTEM_PROMPT = """You are an expert academic advisor AI. Analyze student academic performance data and provide:
1. Per-subject performance analysis
2. Weakest subject detection with specific remediation strategies
3. Overall performance score (0-100)
4. Subject-based resource recommendations (specific books, websites, videos)
5. Personalized study plan generation

Be specific, actionable, and encouraging. Format your response as plain JSON without markdown code blocks.
"""

INSIGHTS_PROMPT = """Analyze this student marks data and provide insights:

{marks_data}

Return ONLY a valid JSON object with this exact structure (no markdown, no explanations). IMPORTANT: All arrays must contain simple strings, NOT objects:
{{"performance_score": 85, "overall_analysis": "summary text here", "strongest_subjects": ["Math", "Science"], "weakest_subjects": ["History"], "subject_analysis": {{"Math": "analysis text here", "Science": "analysis text"}}, "recommendations": ["recommendation text 1", "recommendation text 2"], "resources": {{"Math": ["resource 1", "resource 2"], "Science": ["resource 1"]}}}}
"""

STUDY_PLAN_PROMPT = """Based on this student's marks data and identified weaknesses:

{marks_data}

weak_subjects: {weak_subjects}

Generate ONLY a valid JSON object with this exact structure (no markdown, no explanations). IMPORTANT: All arrays must contain simple strings, NOT objects:
{{"study_plan": "strategy text here", "weekly_schedule": {{"monday": ["task 1", "task 2"], "tuesday": ["task 1"]}}, "subject_breakdown": {{"subject name": "tips text here"}}}}
"""


def extract_json(text: str) -> dict | None:
    text = text.strip()
    text = re.sub(r"^```json\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^```\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", text)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
    return None


def normalize_to_strings(obj: dict) -> dict:
    """Recursively normalize all arrays to contain only strings."""
    result = {}
    for key, value in obj.items():
        if isinstance(value, list):
            result[key] = [_normalize_value(item) for item in value]
        elif isinstance(value, dict):
            result[key] = normalize_to_strings(value)
        else:
            result[key] = value
    return result


def _normalize_value(item: any) -> str:
    """Convert any value to a readable string."""
    if isinstance(item, str):
        return item
    elif isinstance(item, dict):
        for k in ['name', 'title', 'url', 'link', 'description']:
            if k in item and isinstance(item[k], str):
                return item[k]
        return json.dumps(item)
    else:
        return str(item)


def generate_insights(marks_data: list[dict]) -> dict:
    avg_marks = (
        sum(d["marks"] for d in marks_data) / len(marks_data) if marks_data else 0
    )

    if not settings.LLM_API_KEY:
        return _default_insights(avg_marks, "LLM_API_KEY not configured")

    formatted_data = json.dumps(marks_data, indent=2)
    prompt = INSIGHTS_PROMPT.format(marks_data=formatted_data)

    try:
        response = requests.post(
            f"{settings.LLM_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.LLM_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.LLM_MODEL,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.7,
                "max_tokens": 2000,
            },
            timeout=60,
        )
        
        print(f"LLM Response Status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            if content:
                print(f"LLM Raw Response: {content[:300]}")
                parsed = extract_json(content)
                if parsed:
                    normalized = normalize_to_strings(parsed)
                    print(f"Normalized Insights: {normalized}")
                    return normalized
                else:
                    print(f"Failed to parse JSON from LLM response: {content[:200]}")
        else:
            print(f"LLM API Error: {response.status_code} - {response.text[:200]}")
    except Exception as e:
        print(f"LLM Request Error: {e}")

    return _default_insights(avg_marks, "LLM request failed")


def generate_study_plan(marks_data: list[dict], weak_subjects: list[str]) -> dict:
    if not settings.LLM_API_KEY:
        return _default_study_plan("LLM_API_KEY not configured")

    formatted_data = json.dumps(marks_data, indent=2)
    prompt = STUDY_PLAN_PROMPT.format(
        marks_data=formatted_data, 
        weak_subjects=", ".join(weak_subjects) if weak_subjects else "none identified"
    )

    try:
        response = requests.post(
            f"{settings.LLM_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.LLM_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.LLM_MODEL,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.8,
                "max_tokens": 2500,
            },
            timeout=60,
        )
        
        print(f"Study Plan LLM Response Status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            if content:
                print(f"Study Plan Raw Response: {content[:300]}")
                parsed = extract_json(content)
                if parsed:
                    normalized = normalize_to_strings(parsed)
                    return normalized
                else:
                    print(f"Failed to parse JSON from study plan LLM response: {content[:200]}")
        else:
            print(f"Study Plan LLM API Error: {response.status_code} - {response.text[:200]}")
    except Exception as e:
        print(f"Study Plan LLM Request Error: {e}")

    return _default_study_plan("LLM request failed")


def _default_insights(avg_marks: float, reason: str) -> dict:
    print(f"Using default insights: {reason}")
    return {
        "performance_score": round(avg_marks),
        "overall_analysis": f"Based on the uploaded data, students achieved an average score of {round(avg_marks)}%. {'Please configure a valid LLM_API_KEY for detailed AI-powered insights.' if 'LLM_API_KEY' in reason else reason}",
        "strongest_subjects": [],
        "weakest_subjects": [],
        "subject_analysis": {},
        "recommendations": [
            "Regular practice and revision",
            "Focus on weak areas identified in assessments",
            "Seek help from teachers for difficult topics"
        ],
        "resources": {},
    }


def _default_study_plan(reason: str) -> dict:
    print(f"Using default study plan: {reason}")
    return {
        "study_plan": "Please configure LLM_API_KEY to generate a personalized study plan.",
        "weekly_schedule": {},
        "subject_breakdown": {},
    }
