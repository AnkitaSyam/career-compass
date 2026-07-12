from sqlalchemy.orm import Session
from sqlalchemy import or_
from datetime import datetime, timedelta
import re
import models
import groq_client
from config import AI_REFRESH_DAYS

def get_careers(db: Session):
    return db.query(models.Career).all()

def get_career_by_id(db: Session, career_id: str):
    return db.query(models.Career).filter(models.Career.id == career_id).first()

def get_career_by_id_enriched(db: Session, career_id: str):
    """
    Fetches the career by ID. If the career is legacy/thin and has not been enriched yet,
    triggers an on-demand enrichment call to Groq and commits the result.
    """
    career = get_career_by_id(db, career_id)
    if not career:
        return None

    # Detect if thin
    is_thin = False
    if career.description and "Professional role working in the field of" in career.description:
        is_thin = True
    elif not career.role_details or len(career.role_details.strip()) < 10:
        is_thin = True

    # If thin and has not been enriched before
    if is_thin and career.enriched_at is None:
        try:
            print(f"[AI career enrichment] Enriching thin legacy career '{career.title}' (ID: {career_id})...")
            interest_names = [i.name for i in career.interests]
            path_name = career.path_obj.name if career.path_obj else "General"

            enriched_data = groq_client.enrich_career(career.title, path_name, interest_names)

            roadmap = enriched_data.get("educational_roadmap") or []
            if isinstance(roadmap, list):
                roadmap_str = " || ".join(str(step) for step in roadmap)
            else:
                roadmap_str = str(roadmap)

            # Update the Career row
            career.description = enriched_data.get("short_description")
            career.role_details = enriched_data.get("about")
            career.education_path = roadmap_str
            career.salary_range = enriched_data.get("salary_range")
            career.growth_outlook = enriched_data.get("growth_outlook")
            career.enriched_at = datetime.utcnow()

            _associate_colleges_and_exams(db, career, enriched_data)
            db.commit()
            print(f"[AI career enrichment] Successfully enriched career '{career.title}'!")
        except Exception as e:
            print(f"[AI career enrichment] Failed to enrich career '{career.title}': {e}")

    return career

def get_careers_by_path(db: Session, path_name: str):
    return db.query(models.Career).join(models.Path).filter(models.Path.name.ilike(path_name)).all()

def get_careers_by_interest(db: Session, interest_name: str):
    return db.query(models.Career).join(models.Career.interests).filter(models.Interest.name.ilike(interest_name)).all()

def get_paths(db: Session):
    return db.query(models.Path).all()

def get_interests(db: Session):
    return db.query(models.Interest).all()

def get_exams(db: Session):
    return db.query(models.Exam).all()

def get_exam_by_id(db: Session, exam_id: str):
    return db.query(models.Exam).filter(models.Exam.id == exam_id).first()

def get_colleges(db: Session):
    return db.query(models.College).all()

def get_college_by_id(db: Session, college_id: int):
    return db.query(models.College).filter(models.College.id == college_id).first()

def search_all(db: Session, keyword: str):
    careers = db.query(models.Career).filter(
        or_(
            models.Career.title.ilike(f"%{keyword}%"),
            models.Career.description.ilike(f"%{keyword}%"),
            models.Career.role_details.ilike(f"%{keyword}%")
        )
    ).all()

    exams = db.query(models.Exam).filter(
        or_(
            models.Exam.title.ilike(f"%{keyword}%"),
            models.Exam.purpose.ilike(f"%{keyword}%"),
            models.Exam.eligibility.ilike(f"%{keyword}%")
        )
    ).all()

    colleges = db.query(models.College).filter(
        models.College.name.ilike(f"%{keyword}%")
    ).all()

    return {
        "careers": careers,
        "exams": exams,
        "colleges": colleges
    }


# ---------------------------------------------------------------------------
# AI-assisted career generation (Groq)
# ---------------------------------------------------------------------------

def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "role"


def _interests_key(interest_names):
    return ",".join(sorted(n.strip().lower() for n in interest_names if n and n.strip()))


def _get_or_create_path(db: Session, path_name: str) -> models.Path:
    path_obj = db.query(models.Path).filter(models.Path.name.ilike(path_name)).first()
    if not path_obj:
        path_obj = models.Path(name=path_name)
        db.add(path_obj)
        db.flush()
    return path_obj


def _get_or_create_interest(db: Session, interest_name: str) -> models.Interest:
    interest = db.query(models.Interest).filter(models.Interest.name.ilike(interest_name)).first()
    if not interest:
        interest = models.Interest(name=interest_name)
        db.add(interest)
        db.flush()
    return interest


def _unique_career_id(db: Session, title: str) -> str:
    base = _slugify(title)
    candidate = base
    suffix = 2
    while db.query(models.Career.id).filter(models.Career.id == candidate).first():
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate


def _associate_colleges_and_exams(db: Session, career: models.Career, item: dict):
    # Associate colleges
    colleges = item.get("colleges") or []
    if isinstance(colleges, list):
        for col in colleges:
            name = (col.get("name") or "").strip()
            location = (col.get("location") or "India").strip()
            tier = (col.get("tier") or "Top").strip()
            if not name:
                continue
            # Ensure tier is one of "Top", "Tier 2", "Tier 3"
            if tier not in ["Top", "Tier 2", "Tier 3"]:
                if "1" in tier or "first" in tier.lower() or "top" in tier.lower():
                    tier = "Top"
                elif "2" in tier or "second" in tier.lower():
                    tier = "Tier 2"
                else:
                    tier = "Tier 3"
            
            # Look up or create the college
            college = db.query(models.College).filter(
                models.College.name.ilike(name),
                models.College.location.ilike(location)
            ).first()
            if not college:
                college = models.College(
                    name=name,
                    location=location,
                    tier=tier,
                    website_url=col.get("website_url"),
                    short_description=col.get("short_description")
                )
                db.add(college)
                db.flush()
            
            # Associate to career if not already
            if college not in career.colleges:
                career.colleges.append(college)

    # Associate exams
    exams = item.get("entrance_exams") or []
    if isinstance(exams, list):
        for ex in exams:
            ex_id = (ex.get("id") or "").strip()
            title = (ex.get("title") or ex_id or "").strip()
            if not ex_id:
                continue
            
            # Look up or create the exam
            exam = db.query(models.Exam).filter(models.Exam.id == ex_id).first()
            if not exam:
                exam = models.Exam(
                    id=ex_id,
                    title=title,
                    purpose=ex.get("purpose") or "",
                    eligibility=ex.get("eligibility") or "",
                    timeline=ex.get("timeline") or ""
                )
                db.add(exam)
                db.flush()
            
            # Associate to career if not already
            if exam not in career.exams:
                career.exams.append(exam)


def save_ai_colleges_and_exams(db: Session, colleges_list: list, exams_list: list):
    """
    Checks if colleges and exams exist in the database, and inserts them if they do not.
    Returns lists of actual model instances from the database.
    """
    db_colleges = []
    db_exams = []

    # 1. Process colleges
    if isinstance(colleges_list, list):
        for col in colleges_list:
            name = (col.get("name") or "").strip()
            location = (col.get("location") or "India").strip()
            tier = (col.get("tier") or "Top").strip()
            if not name:
                continue

            if tier not in ["Top", "Tier 2", "Tier 3"]:
                if "1" in tier or "first" in tier.lower() or "top" in tier.lower():
                    tier = "Top"
                elif "2" in tier or "second" in tier.lower():
                    tier = "Tier 2"
                else:
                    tier = "Tier 3"

            college = db.query(models.College).filter(
                models.College.name.ilike(name),
                models.College.location.ilike(location)
            ).first()

            if not college:
                college = models.College(
                    name=name,
                    location=location,
                    tier=tier,
                    website_url=col.get("website_url"),
                    short_description=col.get("short_description")
                )
                db.add(college)
                db.flush()
            db_colleges.append(college)

    # 2. Process exams
    if isinstance(exams_list, list):
        for ex in exams_list:
            ex_id = (ex.get("id") or "").strip()
            title = (ex.get("title") or ex_id or "").strip()
            if not ex_id:
                continue

            exam = db.query(models.Exam).filter(models.Exam.id == ex_id).first()
            if not exam:
                exam = models.Exam(
                    id=ex_id,
                    title=title,
                    purpose=ex.get("purpose") or "",
                    eligibility=ex.get("eligibility") or "",
                    timeline=ex.get("timeline") or ""
                )
                db.add(exam)
                db.flush()
            db_exams.append(exam)

    db.commit()
    return db_colleges, db_exams


def get_or_generate_careers(db: Session, path_name: str, interest_names: list):
    """
    Returns the list of Career rows for a given path (+ optional interest
    filter), generating new AI careers via Groq if this combo hasn't been
    checked in the last AI_REFRESH_DAYS days. Newly generated roles are
    persisted to the DB, so they show up instantly on future page loads
    without calling the AI again -- only genuinely new/emerging roles get
    added over time.
    """
    path_obj = db.query(models.Path).filter(models.Path.name.ilike(path_name)).first()

    key = _interests_key(interest_names) if interest_names else ""
    log_entry = db.query(models.GenerationLog).filter(
        models.GenerationLog.path_name == path_name,
        models.GenerationLog.interests_key == key,
    ).first()

    is_stale = (
        log_entry is None
        or log_entry.last_generated < datetime.utcnow() - timedelta(days=AI_REFRESH_DAYS)
    )

    if is_stale:
        existing_titles = []
        if path_obj:
            existing_titles = [c.title for c in path_obj.careers]

        try:
            print(f"[AI career generation] Requesting new careers for path '{path_name}' and interests {interest_names}...")
            new_careers = groq_client.generate_careers(path_name, interest_names, existing_titles)
            print(f"[AI career generation] Successfully generated {len(new_careers)} new careers!")
        except Exception as e:
            new_careers = []
            print(f"[AI career generation] Skipped due to error: {e}")

        if new_careers:
            if not path_obj:
                path_obj = _get_or_create_path(db, path_name)

            interest_objs = [_get_or_create_interest(db, name) for name in interest_names] if interest_names else []
            existing_titles_lower = {t.lower() for t in existing_titles}

            for item in new_careers:
                title = (item.get("title") or "").strip()
                if not title or title.lower() in existing_titles_lower:
                    continue
                existing_titles_lower.add(title.lower())

                roadmap = item.get("educational_roadmap") or []
                if isinstance(roadmap, list):
                    roadmap_str = " || ".join(str(step) for step in roadmap)
                else:
                    roadmap_str = str(roadmap)

                career = models.Career(
                    id=_unique_career_id(db, title),
                    title=title,
                    path_obj=path_obj,
                    description=item.get("short_description"),
                    role_details=item.get("about"),
                    education_path=roadmap_str,
                    salary_range=item.get("salary_range"),
                    growth_outlook=item.get("growth_outlook"),
                    source="ai",
                    generated_at=datetime.utcnow(),
                )
                for interest in interest_objs:
                    career.interests.append(interest)

                _associate_colleges_and_exams(db, career, item)
                db.add(career)

        # Record that we checked this combo now, whether or not new careers
        # were actually added, so we don't hammer the API on repeat visits.
        if log_entry:
            log_entry.last_generated = datetime.utcnow()
        else:
            log_entry = models.GenerationLog(
                path_name=path_name,
                interests_key=key,
                last_generated=datetime.utcnow(),
            )
            db.add(log_entry)

        db.commit()
        path_obj = db.query(models.Path).filter(models.Path.name.ilike(path_name)).first()

    if not path_obj:
        return []

    results = list(path_obj.careers)
    if interest_names:
        lowered = {n.lower() for n in interest_names}
        results = [c for c in results if any(i.name.lower() in lowered for i in c.interests)]

    return results
