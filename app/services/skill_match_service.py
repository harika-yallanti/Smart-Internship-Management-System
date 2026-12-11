from app.services.ai_resume_service import (
    detect_skills,
    contains_term,
    SKILL_CATALOG
)


def get_required_skill_items(required_skills):
    if isinstance(required_skills, str):
        items = required_skills.split(",")
    elif isinstance(required_skills, list):
        items = required_skills
    else:
        items = []

    return list(dict.fromkeys(
        str(item).strip()
        for item in items
        if item and str(item).strip()
    ))


def analyze_resume_skill_match(resume_text, required_skills):
    required = get_required_skill_items(required_skills)

    if not resume_text or not resume_text.strip() or not required:
        return {
            "score": None,
            "matched_skills": [],
            "missing_skills": [],
            "suggestions": []
        }

    detected = set(detect_skills(resume_text))

    alias_lookup = {}

    for skill, aliases in SKILL_CATALOG.items():
        alias_lookup[skill.casefold()] = skill

        for alias in aliases:
            alias_lookup[alias.casefold()] = skill

    matched_skills = []
    missing_skills = []

    for required_skill in required:
        canonical_skill = alias_lookup.get(
            required_skill.casefold()
        )

        if canonical_skill:
            is_matched = canonical_skill in detected
        else:
            is_matched = contains_term(
                resume_text,
                required_skill
            )

        if is_matched:
            matched_skills.append(required_skill)
        else:
            missing_skills.append(required_skill)

    score = round(
        (len(matched_skills) / len(required)) * 100,
        2
    )

    suggestions = [
        f"Strengthen your knowledge of {skill} and demonstrate it through a practical project."
        for skill in missing_skills
    ]

    return {
        "score": score,
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "suggestions": suggestions
    }
