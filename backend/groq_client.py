"""
Thin wrapper around the Groq (OpenAI-compatible) chat completions API.

Used to generate new career suggestions on demand instead of hand-typing
every possible role into careers.json. Results are cached by the caller
(see crud.get_or_generate_careers) so this only gets called once per
(path, interests) combo every AI_REFRESH_DAYS.
"""
import json
import requests

from config import GROQ_API_KEY, GROQ_MODEL, GROQ_API_URL, AI_CAREERS_PER_BATCH


class GroqNotConfigured(Exception):
    """Raised when GROQ_API_KEY hasn't been set."""
    pass


SYSTEM_PROMPT = (
    "You are a careers-database generator for an Indian student career-guidance "
    "app called CareerCompass. Given a broad career PATH and a specific INTEREST "
    "area within it, you output a JSON object listing real, currently relevant "
    "job roles (including newer / emerging roles that have appeared recently in "
    "the industry) that a student could aim for. "
    "Respond with ONLY a JSON object of the shape "
    '{"careers": [{"title": str, "short_description": str, "about": str, '
    '"educational_roadmap": [str, ...], "salary_range": str, "growth_outlook": str, '
    '"colleges": [{"name": str, "location": "India" | "Abroad", "tier": "Top" | "Tier 2" | "Tier 3", "website_url": str, "short_description": str}], '
    '"entrance_exams": [{"id": str, "title": str, "purpose": str, "eligibility": str, "timeline": str}]}]}. '
    "No markdown, no commentary outside the JSON. "
    "short_description: one sentence. about: 2-3 sentences on what the role involves. "
    "educational_roadmap: 3-6 ordered steps a student in India would take, starting from Class 12. "
    "salary_range: an approximate Indian LPA range like '₹6-14 LPA'. "
    "growth_outlook: a short phrase describing hiring demand/trend. "
    "For each career, you MUST suggest 4-8 real, relevant colleges/universities spanning all tiers (include a mix: at least some in 'Top', 'Tier 2', and 'Tier 3') "
    "with location either 'India' or 'Abroad'. "
    "Also suggest 1-3 real entrance exams (e.g. CLAT, UCEED, NIFT, JEE-Main, etc.) that are relevant for entry into these courses."
)


def generate_careers(path_name: str, interest_names: list[str], existing_titles: list[str]):
    """
    Ask Groq for a batch of career roles for the given path + interests.
    Returns a list of dicts (see SYSTEM_PROMPT for shape). Raises on
    network/API errors or if GROQ_API_KEY isn't set -- callers should catch
    and fail gracefully (fall back to whatever's already in the DB).
    """
    if not GROQ_API_KEY:
        raise GroqNotConfigured("GROQ_API_KEY is not set")

    interests_str = ", ".join(interest_names) if interest_names else "General"
    existing_str = ", ".join(existing_titles) if existing_titles else "(none yet)"

    user_prompt = (
        f"PATH: {path_name}\n"
        f"INTEREST(S): {interests_str}\n"
        f"Already-listed roles (do NOT repeat these, suggest different ones): {existing_str}\n\n"
        f"Suggest {AI_CAREERS_PER_BATCH} job roles for this path/interest combo. "
        "Prioritize roles that are currently in demand or newly emerging in the "
        "industry right now, alongside solid well-established options."
    )

    payload = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.6,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }

    resp = requests.post(GROQ_API_URL, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    content = data["choices"][0]["message"]["content"]
    parsed = json.loads(content)
    careers = parsed.get("careers", [])
    if not isinstance(careers, list):
        return []
    return careers


def enrich_career(title: str, path_name: str, interest_names: list[str]) -> dict:
    """
    Ask Groq to enrich a specific existing career title with detailed content.
    Returns a dict with: short_description, about, educational_roadmap, salary_range, growth_outlook.
    """
    if not GROQ_API_KEY:
        raise GroqNotConfigured("GROQ_API_KEY is not set")

    interests_str = ", ".join(interest_names) if interest_names else "General"

    user_prompt = (
        f"PATH: {path_name}\n"
        f"INTEREST(S): {interests_str}\n"
        f"CAREER TITLE TO ENRICH: {title}\n\n"
        f"Provide real, comprehensive details for this specific career. "
        f"Ensure you output details that accurately describe this career role in India. "
        f"Fill in all the fields in the JSON object."
    )

    payload = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.4,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }

    resp = requests.post(GROQ_API_URL, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    content = data["choices"][0]["message"]["content"]
    parsed = json.loads(content)
    careers = parsed.get("careers", [])
    if not isinstance(careers, list) or len(careers) == 0:
        raise ValueError("Invalid response: 'careers' list in JSON response is empty or missing")
    return careers[0]


COLLEGES_SYSTEM_PROMPT = (
    "You are an AI College Advisor for CareerCompass, an Indian student career guidance platform. "
    "Your goal is to answer queries about colleges, universities, admission options, rankings, and criteria. "
    "Provide a detailed, helpful, and readable explanation in markdown. "
    "Additionally, suggest concrete, real colleges and entrance exams relevant to the query. "
    "Respond with ONLY a JSON object of the shape: "
    '{"answer": str, '
    '"colleges": [{"name": str, "location": "India" | "Abroad", "tier": "Top" | "Tier 2" | "Tier 3", "website_url": str, "short_description": str}], '
    '"exams": [{"id": str, "title": str, "purpose": str, "eligibility": str, "timeline": str}]}. '
    "No markdown, no commentary outside the JSON. The 'answer' field itself should contain the rich markdown text answer."
)

EXAMS_SYSTEM_PROMPT = (
    "You are an AI Entrance Exam Advisor for CareerCompass, an Indian student career guidance platform. "
    "Your goal is to answer queries about entrance exams, preparation strategies, syllabus, patterns, timelines, and comparisons. "
    "Provide a detailed, structured, and helpful explanation in markdown (including bullet points, timelines, or steps where appropriate). "
    "Additionally, suggest concrete, real entrance exams and colleges relevant to the query. "
    "Respond with ONLY a JSON object of the shape: "
    '{"answer": str, '
    '"exams": [{"id": str, "title": str, "purpose": str, "eligibility": str, "timeline": str}], '
    '"colleges": [{"name": str, "location": "India" | "Abroad", "tier": "Top" | "Tier 2" | "Tier 3", "website_url": str, "short_description": str}]}. '
    "No markdown, no commentary outside the JSON. The 'answer' field itself should contain the rich markdown text answer."
)


def consult_colleges(query: str, db_colleges: list[str]) -> dict:
    """
    Ask Groq for college advice and suggestions matching a student's query.
    Returns a dict with 'answer' (markdown), 'colleges' list, and 'exams' list.
    """
    if not GROQ_API_KEY:
        raise GroqNotConfigured("GROQ_API_KEY is not set")

    existing_str = ", ".join(db_colleges) if db_colleges else "(none yet)"
    user_prompt = (
        f"Query: {query}\n\n"
        f"Existing colleges in database (reference or suggest these if relevant): {existing_str}\n\n"
        "Answer the query in detail, explaining admission options, rankings, and tips. Suggest 3-8 real colleges and 1-3 relevant entrance exams. Prefer returning existing colleges from the list if they fit, but you can also suggest new ones. Return only the JSON object."
    )

    payload = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "system", "content": COLLEGES_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.5,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }

    resp = requests.post(GROQ_API_URL, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    content = data["choices"][0]["message"]["content"]
    parsed = json.loads(content)
    return {
        "answer": parsed.get("answer", ""),
        "colleges": parsed.get("colleges", []),
        "exams": parsed.get("exams", [])
    }


def consult_exams(query: str, db_exams: list[str]) -> dict:
    """
    Ask Groq for exam preparation advice and suggestions matching a student's query.
    Returns a dict with 'answer' (markdown), 'exams' list, and 'colleges' list.
    """
    if not GROQ_API_KEY:
        raise GroqNotConfigured("GROQ_API_KEY is not set")

    existing_str = ", ".join(db_exams) if db_exams else "(none yet)"
    user_prompt = (
        f"Query: {query}\n\n"
        f"Existing exams in database (reference or suggest these if relevant): {existing_str}\n\n"
        "Answer the query in detail, explaining prep strategies, syllabus, patterns. Suggest 1-3 real entrance exams and 3-5 relevant target colleges. Prefer returning existing exams from the list if they fit, but you can also suggest new ones. Return only the JSON object."
    )

    payload = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "system", "content": EXAMS_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.5,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }

    resp = requests.post(GROQ_API_URL, headers=headers, json=payload, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    content = data["choices"][0]["message"]["content"]
    parsed = json.loads(content)
    return {
        "answer": parsed.get("answer", ""),
        "exams": parsed.get("exams", []),
        "colleges": parsed.get("colleges", [])
    }

