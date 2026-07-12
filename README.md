# CareerCompass

**Team Name:** Hexora

**Developed By:** Ankita Syam, Aqsa Fathima, Anwa A V

## Overview
CareerCompass is a web application that guides students through career
discovery. Students select a career path and personal interests, and are
matched with relevant careers — combining a curated career database with
generative AI to keep suggestions current and detailed, without manual data
entry.

## Key Features

- **Discovery Wizard:** Students pick a path and interests, then browse
  matched career cards.
- **Career Details:** Each career shows what the role involves, its
  educational roadmap, salary range, growth outlook, entrance exams, and
  colleges.
- **AI-Generated Careers:** The system periodically asks the Groq API for
  new, currently relevant career suggestions per path/interest combo —
  prioritizing emerging roles — and stores them permanently, refreshing only
  after a set interval to keep things fast.
- **AI-Enriched Details:** Careers with generic placeholder text are
  automatically enriched with real, detailed content the first time a
  student views them, then cached.

## Technical Stack

- **Frontend:** HTML, CSS, vanilla JavaScript
- **Backend:** Python (FastAPI)
- **Database:** SQLite via SQLAlchemy
- **AI Integration:** Groq API

## Setup & Run

```bash
# Backend
cd backend
pip install -r requirements.txt
cp ../.env.example .env   # add your GROQ_API_KEY
python seed.py
uvicorn main:app --reload

# Frontend (new terminal)
cd frontend
python -m http.server 5500
```