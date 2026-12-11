import json
import re

from groq import Groq

from app.config import settings


SCORING_RUBRIC = {
    "technical_skills": 25,
    "projects_experience": 20,
    "education_certifications": 15,
    "structure_formatting": 15,
    "achievements_impact": 15,
    "keywords_summary": 10
}


SKILL_CATALOG = {
    "Python": ["python"],
    "Java": ["java"],
    "JavaScript": ["javascript", "js"],
    "TypeScript": ["typescript"],
    "C++": ["c++"],
    "C#": ["c#"],
    "HTML": ["html"],
    "CSS": ["css"],
    "React": ["react", "react.js"],
    "Angular": ["angular"],
    "Vue.js": ["vue", "vue.js"],
    "Node.js": ["node.js", "nodejs"],
    "Express.js": ["express.js", "express"],
    "FastAPI": ["fastapi"],
    "Flask": ["flask"],
    "Django": ["django"],
    "Spring Boot": ["spring boot"],
    "SQL": ["sql"],
    "MySQL": ["mysql"],
    "PostgreSQL": ["postgresql", "postgres"],
    "SQLite": ["sqlite"],
    "MongoDB": ["mongodb"],
    "Redis": ["redis"],
    "REST APIs": ["rest api", "rest apis", "restful api", "restful apis"],
    "GraphQL": ["graphql"],
    "SQLAlchemy": ["sqlalchemy"],
    "Docker": ["docker"],
    "Kubernetes": ["kubernetes"],
    "AWS": ["aws", "amazon web services"],
    "Microsoft Azure": ["azure", "microsoft azure"],
    "Google Cloud": ["google cloud", "gcp"],
    "Git": ["git"],
    "GitHub": ["github"],
    "GitLab": ["gitlab"],
    "Linux": ["linux"],
    "Postman": ["postman"],
    "pytest": ["pytest"],
    "Unit Testing": ["unit testing", "unit tests"],
    "Selenium": ["selenium"],
    "Jenkins": ["jenkins"],
    "CI/CD": ["ci/cd", "continuous integration", "continuous deployment"],
    "GitHub Actions": ["github actions"],
    "Pandas": ["pandas"],
    "NumPy": ["numpy"],
    "TensorFlow": ["tensorflow"],
    "PyTorch": ["pytorch"],
    "Scikit-learn": ["scikit-learn", "sklearn"],
    "Power BI": ["power bi"],
    "Tableau": ["tableau"],
    "Microsoft Excel": ["excel", "microsoft excel"]
}


BACKEND_KEYWORDS = [
    "CI/CD",
    "Unit Testing",
    "Cloud Deployment",
    "API Documentation",
    "Authentication",
    "Caching",
    "Logging",
    "Agile/Scrum",
    "Performance Optimization",
    "Docker",
    "Security"
]


FRONTEND_KEYWORDS = [
    "Responsive Design",
    "Accessibility",
    "Cross-Browser Compatibility",
    "UI Testing",
    "Performance Optimization",
    "REST API Integration",
    "Agile/Scrum"
]


DATA_KEYWORDS = [
    "Data Cleaning",
    "Data Visualization",
    "Statistical Analysis",
    "ETL",
    "Data Modeling",
    "SQL Optimization",
    "Business Intelligence"
]


SECTION_HEADINGS = {
    "PROFESSIONAL SUMMARY",
    "SUMMARY",
    "CAREER OBJECTIVE",
    "OBJECTIVE",
    "TECHNICAL SKILLS",
    "SKILLS",
    "PROJECT EXPERIENCE",
    "PROJECTS",
    "PROJECT EXPERIENCE AND PROJECTS",
    "EXPERIENCE",
    "WORK EXPERIENCE",
    "PROFESSIONAL EXPERIENCE",
    "EDUCATION",
    "ACADEMIC QUALIFICATIONS",
    "CERTIFICATIONS",
    "CERTIFICATES",
    "ACHIEVEMENTS",
    "ACHIEVEMENTS AND ACTIVITIES",
    "ACTIVITIES",
    "ADDITIONAL",
    "ADDITIONAL INFORMATION",
    "PERSONAL DETAILS"
}


def contains_term(text: str, term: str) -> bool:
    pattern = (
        r"(?<![A-Za-z0-9])"
        + re.escape(term)
        + r"(?![A-Za-z0-9])"
    )

    return re.search(pattern, text, re.IGNORECASE) is not None


def detect_skills(resume_text: str) -> list:
    detected = []

    for skill, aliases in SKILL_CATALOG.items():
        if any(contains_term(resume_text, alias) for alias in aliases):
            detected.append(skill)

    return detected


def detect_missing_keywords(resume_text: str) -> list:
    text = resume_text.lower()

    backend_terms = [
        "backend",
        "back-end",
        "api",
        "server",
        "database",
        "fastapi",
        "flask",
        "django",
        "spring boot",
        "sqlalchemy"
    ]

    frontend_terms = [
        "frontend",
        "front-end",
        "user interface",
        "web design",
        "react",
        "angular",
        "vue"
    ]

    data_terms = [
        "data analysis",
        "data analyst",
        "data science",
        "machine learning",
        "data engineering"
    ]

    if any(term in text for term in backend_terms):
        candidates = BACKEND_KEYWORDS
    elif any(term in text for term in frontend_terms):
        candidates = FRONTEND_KEYWORDS
    elif any(term in text for term in data_terms):
        candidates = DATA_KEYWORDS
    else:
        return []

    missing = []

    for keyword in candidates:
        if not contains_term(resume_text, keyword):
            missing.append(keyword)

    return missing[:8]


def clean_list(value, limit=15) -> list:
    if not isinstance(value, list):
        return []

    cleaned = []
    seen = set()

    for item in value:
        if not isinstance(item, (str, int, float)):
            continue

        if isinstance(item, bool):
            continue

        item = str(item).strip()

        if not item:
            continue

        normalized = item.casefold()

        if normalized not in seen:
            cleaned.append(item)
            seen.add(normalized)

    return cleaned[:limit]


def normalize_heading(line: str) -> str:
    return re.sub(r"[^A-Z0-9 ]", "", line.upper()).strip()


def get_section(resume_text: str, headings: list) -> str:
    lines = resume_text.splitlines()
    target_headings = {
        normalize_heading(heading) for heading in headings
    }

    collecting = False
    collected = []

    for line in lines:
        normalized = normalize_heading(line)

        if normalized in target_headings:
            collecting = True
            continue

        if collecting and normalized in SECTION_HEADINGS:
            break

        if collecting:
            collected.append(line)

    return "\n".join(collected).strip()


def has_section(resume_text: str, headings: list) -> bool:
    return bool(get_section(resume_text, headings))


def count_matches(text: str, patterns: list) -> int:
    return sum(
        1 for pattern in patterns
        if re.search(pattern, text, re.IGNORECASE)
    )


def bounded_score(value: float, maximum: float) -> float:
    return round(max(0.0, min(maximum, value)), 2)


def calculate_technical_score(resume_text: str) -> float:
    score = 0.0
    detected = detect_skills(resume_text)

    score += min(len(detected), 12)

    skill_groups = {
        "languages": [
            "Python", "Java", "JavaScript", "TypeScript",
            "C++", "C#", "HTML", "CSS"
        ],
        "frameworks": [
            "React", "Angular", "Vue.js", "Node.js",
            "Express.js", "FastAPI", "Flask", "Django",
            "Spring Boot"
        ],
        "databases": [
            "SQL", "MySQL", "PostgreSQL", "SQLite",
            "MongoDB", "Redis"
        ],
        "tools_testing": [
            "Git", "GitHub", "GitLab", "Linux", "Postman",
            "pytest", "Unit Testing", "Selenium", "Jenkins",
            "Docker", "GitHub Actions"
        ],
        "cloud_data": [
            "AWS", "Microsoft Azure", "Google Cloud",
            "Pandas", "NumPy", "TensorFlow", "PyTorch",
            "Scikit-learn", "Power BI", "Tableau"
        ]
    }

    for group_skills in skill_groups.values():
        if any(skill in detected for skill in group_skills):
            score += 2

    if has_section(
        resume_text,
        ["TECHNICAL SKILLS", "SKILLS"]
    ):
        score += 2

    project_text = get_section(
        resume_text,
        ["PROJECT EXPERIENCE", "PROJECTS", "EXPERIENCE",
         "WORK EXPERIENCE", "PROFESSIONAL EXPERIENCE"]
    )

    if project_text and any(
        skill.lower() in project_text.lower()
        for skill in detected
    ):
        score += 1

    return bounded_score(score, 25)


def calculate_projects_score(resume_text: str) -> float:
    score = 0.0

    project_text = get_section(
        resume_text,
        ["PROJECT EXPERIENCE", "PROJECTS"]
    )

    experience_text = get_section(
        resume_text,
        ["EXPERIENCE", "WORK EXPERIENCE", "PROFESSIONAL EXPERIENCE"]
    )

    combined = "\n".join(
        part for part in [project_text, experience_text] if part
    )

    if project_text:
        score += 2

    project_titles = [
        line.strip()
        for line in project_text.splitlines()
        if "|" in line and len(line.strip()) <= 140
    ]

    score += min(len(project_titles), 2) * 2

    action_patterns = [
        r"\bdeveloped\b",
        r"\bdesigned\b",
        r"\bimplemented\b",
        r"\bbuilt\b",
        r"\bcreated\b",
        r"\boptimized\b",
        r"\bdeployed\b",
        r"\bintegrated\b"
    ]

    score += min(count_matches(combined, action_patterns), 4)

    implementation_patterns = [
        r"\b\d+\s+(?:REST\s+)?API\s+endpoints?\b",
        r"\b(?:database|SQL)\s+quer(?:y|ies|y optimization)\b",
        r"\b(?:authentication|authorization|validation)\b",
        r"\b(?:pagination|parameterized SQL|API integration)\b"
    ]

    score += min(
        count_matches(combined, implementation_patterns),
        4
    )

    if re.search(
        r"\b(?:pytest|unit test|test cases|test scenarios|testing)\b",
        combined,
        re.IGNORECASE
    ):
        score += 1.5

    if re.search(
        r"\b(?:Docker|deployment|deployed|CI/CD|containerized)\b",
        combined,
        re.IGNORECASE
    ):
        score += 1.5

    evidence_lines = [
        line for line in combined.splitlines()
        if re.search(r"\d", line)
    ]

    score += min(len(evidence_lines), 3)

    return bounded_score(score, 20)


def calculate_education_score(resume_text: str) -> float:
    score = 0.0

    education = get_section(
        resume_text,
        ["EDUCATION", "ACADEMIC QUALIFICATIONS"]
    )

    certifications = get_section(
        resume_text,
        ["CERTIFICATIONS", "CERTIFICATES"]
    )

    if re.search(
        r"\b(Bachelor|Master|B\.Tech|B\.E\.|B\.Sc|M\.Tech|"
        r"M\.Sc|BCA|MCA|Ph\.D|Diploma)\b",
        education,
        re.IGNORECASE
    ):
        score += 4

    if re.search(
        r"\b(?:University|College|Institute|School)\b",
        education,
        re.IGNORECASE
    ):
        score += 2

    if re.search(r"\b(?:19|20)\d{2}\b", education):
        score += 2

    if re.search(
        r"\b(?:CGPA|GPA|Percentage|Percent)\s*[:\-]?\s*\d",
        education,
        re.IGNORECASE
    ):
        score += 2

    if re.search(
        r"\b(?:coursework|relevant courses|subjects)\b",
        education,
        re.IGNORECASE
    ):
        score += 2

    certification_lines = [
        line.strip()
        for line in certifications.splitlines()
        if len(line.strip()) > 5
    ]

    score += min(len(certification_lines), 3)

    return bounded_score(score, 15)


def calculate_structure_score(resume_text: str) -> float:
    score = 0.0

    recognized_headings = [
        "PROFESSIONAL SUMMARY",
        "TECHNICAL SKILLS",
        "PROJECT EXPERIENCE",
        "EDUCATION",
        "CERTIFICATIONS",
        "ACHIEVEMENTS"
    ]

    for heading in recognized_headings:
        if has_section(resume_text, [heading]):
            score += 1

    if re.search(
        r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
        resume_text,
        re.IGNORECASE
    ):
        score += 2

    if re.search(
        r"(?:\+?\d[\d\s().-]{7,}\d)",
        resume_text
    ):
        score += 1

    if re.search(
        r"\b(?:India|Hyderabad|Bengaluru|Mumbai|Chennai|Delhi|"
        r"Pune|Remote)\b",
        resume_text,
        re.IGNORECASE
    ):
        score += 1

    if re.search(r"\b(?:19|20)\d{2}\b", resume_text):
        score += 1

    if re.search(
        r"\b(?:Present|Current|Presently)\b",
        resume_text,
        re.IGNORECASE
    ):
        score += 1

    if len(resume_text.split()) >= 150:
        score += 1

    if len(resume_text.splitlines()) >= 12:
        score += 1

    if has_section(
        resume_text,
        ["PROFESSIONAL SUMMARY", "SUMMARY", "CAREER OBJECTIVE"]
    ):
        score += 1

    if len(resume_text.split()) >= 250:
        score += 1

    if re.search(r"(?m)^\s*(?:[-•*]|\d+[.)])\s+", resume_text):
        score += 1

    return bounded_score(score, 15)


def calculate_achievements_score(resume_text: str) -> float:
    score = 0.0

    achievement_text = get_section(
        resume_text,
        ["ACHIEVEMENTS", "ACHIEVEMENTS AND ACTIVITIES", "ACTIVITIES"]
    )

    project_text = get_section(
        resume_text,
        ["PROJECT EXPERIENCE", "PROJECTS"]
    )

    experience_text = get_section(
        resume_text,
        ["EXPERIENCE", "WORK EXPERIENCE", "PROFESSIONAL EXPERIENCE"]
    )

    combined = "\n".join(
        part for part in [
            achievement_text,
            project_text,
            experience_text
        ] if part
    )

    numeric_evidence = [
        line for line in combined.splitlines()
        if re.search(r"\b\d+(?:\.\d+)?\+?\b", line)
    ]

    score += min(len(numeric_evidence), 5) * 1.5

    recognition_patterns = [
        r"\b(?:award|awarded|winner|won|rank|ranked)\b",
        r"\b(?:first|second|third|1st|2nd|3rd)\s+place\b"
    ]

    score += min(
        count_matches(combined, recognition_patterns),
        2
    )

    contribution_patterns = [
        r"\b(?:led|organized|coordinated|delivered)\b",
        r"\b(?:collaborated|contributed|mentored|managed)\b"
    ]

    score += min(
        count_matches(combined, contribution_patterns),
        2
    )

    if re.search(
        r"\b(?:team|peers|members|collaborated)\b",
        combined,
        re.IGNORECASE
    ):
        score += 1.5

    impact_patterns = [
        r"\b(?:reduced|increased|improved|optimized)\b",
        r"\b(?:saved|achieved|completed|accelerated)\b"
    ]

    score += min(
        count_matches(combined, impact_patterns),
        2
    )

    if achievement_text:
        score += 1

    return bounded_score(score, 15)


def calculate_keywords_score(resume_text: str) -> float:
    score = 0.0

    summary = get_section(
        resume_text,
        ["PROFESSIONAL SUMMARY", "SUMMARY", "CAREER OBJECTIVE"]
    )

    if summary:
        score += 2

    if re.search(
        r"\b(?:developer|engineer|analyst|designer|intern|"
        r"programmer|specialist|administrator)\b",
        summary,
        re.IGNORECASE
    ):
        score += 2

    relevant_terms = [
        "software",
        "backend",
        "frontend",
        "database",
        "API",
        "cloud",
        "development",
        "testing",
        "automation",
        "performance"
    ]

    matching_terms = sum(
        1 for term in relevant_terms
        if contains_term(summary, term)
    )

    score += min(matching_terms, 4)

    summary_word_count = len(summary.split())

    if 30 <= summary_word_count <= 100:
        score += 2
    elif 15 <= summary_word_count < 30 or 100 < summary_word_count <= 130:
        score += 1

    return bounded_score(score, 10)


def calculate_category_scores(resume_text: str) -> dict:
    return {
        "technical_skills": calculate_technical_score(resume_text),
        "projects_experience": calculate_projects_score(resume_text),
        "education_certifications": calculate_education_score(resume_text),
        "structure_formatting": calculate_structure_score(resume_text),
        "achievements_impact": calculate_achievements_score(resume_text),
        "keywords_summary": calculate_keywords_score(resume_text)
    }


def analyze_resume(resume_text: str) -> dict:
    if not settings.GROQ_API_KEY:
        raise ValueError("Groq API key is not configured.")

    if not resume_text or not resume_text.strip():
        raise ValueError("The resume does not contain readable text.")

    resume_text = resume_text.strip()

    if len(resume_text) < 100:
        raise ValueError(
            "The extracted resume text is too short for reliable analysis."
        )

    category_scores = calculate_category_scores(resume_text)
    ats_score = round(sum(category_scores.values()), 2)

    prompt = f"""
You are an experienced resume reviewer and ATS-style resume analyzer.

Review the supplied resume and return constructive, evidence-based
written feedback.

Return only valid JSON with this exact structure:

{{
    "summary": "Concise overall assessment.",
    "strengths": [
        "Specific strength supported by resume evidence."
    ],
    "weaknesses": [
        "Specific area requiring improvement."
    ],
    "suggestions": [
        "Actionable recommendation."
    ],
    "formatting_feedback": [
        "Feedback about structure and readability based on extracted text."
    ]
}}

RULES:
- Do not calculate or return any scores.
- Do not invent skills, qualifications, metrics, or experience.
- Mention only details supported by the resume.
- Keep feedback specific and constructive.
- Return up to five strengths, weaknesses, suggestions,
  and formatting feedback items.
- Use empty arrays when appropriate.
- Do not include Markdown or text outside JSON.

RESUME TEXT:
{resume_text[:30000]}
"""

    client = Groq(
        api_key=settings.GROQ_API_KEY,
        timeout=60.0,
        max_retries=2
    )

    response = client.chat.completions.create(
        model=settings.GROQ_MODEL,
        messages=[
            {
                "role": "user",
                "content": prompt
            }
        ],
        temperature=0,
        max_completion_tokens=2500
    )

    response_text = response.choices[0].message.content

    if not response_text:
        raise ValueError("The AI returned an empty analysis.")

    response_text = response_text.strip()

    if response_text.startswith("```"):
        lines = response_text.splitlines()

        if lines and lines[0].startswith("```"):
            lines = lines[1:]

        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]

        response_text = "\n".join(lines).strip()

    try:
        result = json.loads(response_text)
    except json.JSONDecodeError as exc:
        raise ValueError(
            "The AI returned an invalid analysis format. Please try again."
        ) from exc

    if not isinstance(result, dict):
        raise ValueError("The AI analysis has an unexpected format.")

    result["category_scores"] = category_scores
    result["ats_score"] = ats_score
    result["strengths"] = clean_list(result.get("strengths"), 5)
    result["weaknesses"] = clean_list(result.get("weaknesses"), 5)
    result["suggestions"] = clean_list(result.get("suggestions"), 5)
    result["formatting_feedback"] = clean_list(
        result.get("formatting_feedback"), 5
    )

    if not isinstance(result.get("summary"), str):
        result["summary"] = ""

    result["detected_skills"] = detect_skills(resume_text)
    result["missing_keywords"] = detect_missing_keywords(resume_text)

    return result
