"""웹 서버: 브라우저 채팅 UI와 스트리밍(SSE) 채팅 API."""

from __future__ import annotations

import json
import threading
import uuid

from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from fagus.bot import FarmChatbot
from fagus.farm import SmartFarm

app = FastAPI(title="Fagus 스마트팜 챗봇")
farm = SmartFarm()  # 모든 사용자가 같은 농장을 본다
sessions: dict[str, FarmChatbot] = {}
sessions_lock = threading.Lock()


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None


def get_bot(session_id: str) -> FarmChatbot:
    with sessions_lock:
        if session_id not in sessions:
            sessions[session_id] = FarmChatbot(farm=farm)
        return sessions[session_id]


@app.post("/api/chat")
def chat(req: ChatRequest):
    session_id = req.session_id or uuid.uuid4().hex
    bot = get_bot(session_id)

    def stream():
        yield f"event: session\ndata: {json.dumps({'session_id': session_id})}\n\n"
        for event in bot.chat(req.message):
            yield f"event: {event.kind}\ndata: {json.dumps(event.data, ensure_ascii=False)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.post("/api/reset")
def reset(req: ChatRequest):
    if req.session_id:
        with sessions_lock:
            sessions.pop(req.session_id, None)
    return {"ok": True}


@app.get("/api/farm")
def farm_status():
    return {"sensors": farm.read_sensors(), "alerts": farm.get_alerts()}


app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def index():
    return FileResponse("static/index.html")
