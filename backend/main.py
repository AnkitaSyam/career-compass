from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from typing import List

from database import SessionLocal, engine
import models
import schemas
import crud

# Ensure tables are created
models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="CareerCompass Backend")

from config import CORS_ORIGINS

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def add_no_cache_headers(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response

# Dependency for database session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@app.get("/")
def home():
    return {"message": "CareerCompass Backend Running"}

@app.get("/careers", response_model=List[schemas.CareerSchema])
def get_careers(db: Session = Depends(get_db)):
    return crud.get_careers(db)

@app.get("/career/{id}", response_model=schemas.CareerSchema)
def get_career(id: str, db: Session = Depends(get_db)):
    career = crud.get_career_by_id_enriched(db, id)
    if not career:
        raise HTTPException(status_code=404, detail="Career not found")
    return career

@app.get("/search")
def search(keyword: str = Query(...), db: Session = Depends(get_db)):
    results = crud.search_all(db, keyword)
    return {
        "careers": [schemas.CareerSchema.model_validate(c) for c in results["careers"]],
        "exams": [schemas.ExamSchema.model_validate(e) for e in results["exams"]],
        "colleges": [schemas.CollegeSchema.model_validate(c) for c in results["colleges"]]
    }

@app.get("/paths", response_model=List[schemas.PathSchema])
def get_paths(db: Session = Depends(get_db)):
    return crud.get_paths(db)

@app.get("/interests", response_model=List[schemas.InterestSchema])
def get_interests(db: Session = Depends(get_db)):
    return crud.get_interests(db)

@app.get("/exams", response_model=List[schemas.ExamSchema])
def get_exams(db: Session = Depends(get_db)):
    return crud.get_exams(db)

@app.get("/exam/{id}", response_model=schemas.ExamSchema)
def get_exam(id: str, db: Session = Depends(get_db)):
    exam = crud.get_exam_by_id(db, id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    return exam

@app.get("/colleges", response_model=List[schemas.CollegeSchema])
def get_colleges(db: Session = Depends(get_db)):
    return crud.get_colleges(db)

@app.get("/college/{id}", response_model=schemas.CollegeSchema)
def get_college(id: int, db: Session = Depends(get_db)):
    college = crud.get_college_by_id(db, id)
    if not college:
        raise HTTPException(status_code=404, detail="College not found")
    return college

@app.get("/careers/by-path/{path}", response_model=List[schemas.CareerSchema])
def get_careers_by_path(path: str, db: Session = Depends(get_db)):
    return crud.get_careers_by_path(db, path)

@app.get("/careers/by-interest/{interest}", response_model=List[schemas.CareerSchema])
def get_careers_by_interest(interest: str, db: Session = Depends(get_db)):
    return crud.get_careers_by_interest(db, interest)

@app.get("/careers/match", response_model=List[schemas.CareerSchema])
def get_careers_match(
    path: str = Query(...),
    interests: str = Query("", description="Comma-separated interest tags"),
    db: Session = Depends(get_db),
):
    """
    Returns careers for a given path (+ optional interest filter),
    automatically generating new AI-suggested careers via Groq when this
    combo hasn't been refreshed in a while (see AI_REFRESH_DAYS). Results
    are cached in the DB so repeat visits/reloads stay fast.
    """
    interest_names = [i.strip() for i in interests.split(",") if i.strip()]
    return crud.get_or_generate_careers(db, path, interest_names)


@app.get("/ai/colleges/consult", response_model=schemas.AIConsultationResponse)
def consult_colleges_ai(query: str = Query(...), db: Session = Depends(get_db)):
    """
    Asks the AI for college advice based on a query. Automatically parses suggested
    colleges and exams from the AI response, inserts them into the DB if new,
    and returns the advice along with matching DB entities.
    """
    import groq_client
    # Get names of existing colleges for AI context
    existing_colleges = [c[0] for c in db.query(models.College.name).all()]
    
    try:
        result = groq_client.consult_colleges(query, existing_colleges)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI Consultation failed: {e}")
        
    db_colleges, db_exams = crud.save_ai_colleges_and_exams(
        db, result.get("colleges") or [], result.get("exams") or []
    )
    
    return {
        "answer": result.get("answer", ""),
        "colleges": db_colleges,
        "exams": db_exams
    }


@app.get("/ai/exams/consult", response_model=schemas.AIConsultationResponse)
def consult_exams_ai(query: str = Query(...), db: Session = Depends(get_db)):
    """
    Asks the AI for exam guidance based on a query. Automatically parses suggested
    exams and colleges from the AI response, inserts them into the DB if new,
    and returns the advice along with matching DB entities.
    """
    import groq_client
    # Get IDs of existing exams for AI context
    existing_exams = [e[0] for e in db.query(models.Exam.id).all()]
    
    try:
        result = groq_client.consult_exams(query, existing_exams)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI Consultation failed: {e}")
        
    db_colleges, db_exams = crud.save_ai_colleges_and_exams(
        db, result.get("colleges") or [], result.get("exams") or []
    )
    
    return {
        "answer": result.get("answer", ""),
        "colleges": db_colleges,
        "exams": db_exams
    }