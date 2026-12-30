"""FastAPI service for the voice support agent."""
import uuid, sqlite3
from fastapi import FastAPI, UploadFile, File
from pydantic import BaseModel
from . import db
from .agent import handle_turn
from .llm import mock_transcribe, mock_synthesize
from .config import DB_PATH

app = FastAPI(title="Voice Support Agent", version="0.1.0")
SESSIONS: dict[str, list] = {}

class Turn(BaseModel):
    text: str

@app.on_event("startup")
def startup():
    db.init_db()

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/calls")
def start_call():
    sid = str(uuid.uuid4())[:8]
    SESSIONS[sid] = []
    return {"session_id": sid}

@app.post("/calls/{session_id}/turn")
def send_turn(session_id: str, turn: Turn):
    result = handle_turn(session_id, turn.text, DB_PATH)
    SESSIONS.setdefault(session_id, []).append(result)
    return result

@app.post("/calls/{session_id}/audio")
async def send_audio(session_id: str, file: UploadFile = File(...)):
    data = await file.read()
    transcript = mock_transcribe(data, file.filename or "")
    result = handle_turn(session_id, transcript, DB_PATH)
    SESSIONS.setdefault(session_id, []).append(result)
    return {**result, "audio_filename": file.filename, "tts_preview": mock_synthesize(result["reply"]).decode()}

@app.get("/calls/{session_id}")
def get_call(session_id: str):
    return {"session_id": session_id, "turns": SESSIONS.get(session_id, [])}

@app.get("/review-queue")
def review_queue():
    conn = db.connect(DB_PATH)
    rows = conn.execute("SELECT * FROM escalations ORDER BY id DESC LIMIT 50").fetchall()
    conn.close()
    return {"escalations": [dict(r) for r in rows]}
