from typing import List
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from rag_engine import LibriyaEngine

app = FastAPI(
    title="Libriya API — Perpustakaan UIN SGD Bandung",
    description="Backend API untuk layanan chatbot Perpustakaan UIN Sunan Gunung Djati Bandung",
    version="1.0.0",
)

engine = LibriyaEngine()


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: List[ChatMessage]


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "app": "Libriya",
        "chunks_loaded": len(engine.chunks),
    }


@app.post("/chat")
def chat_endpoint(request: ChatRequest):
    if not request.messages:
        raise HTTPException(status_code=400, detail="Pesan tidak boleh kosong")
    try:
        msgs = [{"role": m.role, "content": m.content} for m in request.messages]
        reply = engine.generate_response(msgs)
        return {"reply": reply}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/chat/stream")
def chat_stream_endpoint(request: ChatRequest):
    if not request.messages:
        raise HTTPException(status_code=400, detail="Pesan tidak boleh kosong")
    msgs = [{"role": m.role, "content": m.content} for m in request.messages]

    def event_generator():
        try:
            for token in engine.stream_response(msgs):
                yield token
        except Exception as e:
            yield f"\n⚠️ Terjadi kendala pada sistem: {str(e)}"

    return StreamingResponse(event_generator(), media_type="text/plain")
