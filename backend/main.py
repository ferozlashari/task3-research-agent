"""FastAPI server for the research agent.  Run: uvicorn main:app --reload --port 8000"""
import json
import os
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

import agent

app = FastAPI(title="Research Agent API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


class AgentRequest(BaseModel):
    question: str = Field(min_length=3)
    provider: Literal["gemini", "openai"] = "gemini"


@app.get("/api/tools")
def tools():
    return {name: desc for name, (_, desc) in agent.TOOLS.items()}


@app.get("/api/files")
def files():
    return {"files": agent.list_workspace_files()}


@app.post("/api/files")
def upload_file(file: UploadFile = File(...)):
    name = Path(file.filename or "").name
    if Path(name).suffix.lower() not in agent.READABLE_EXT:
        raise HTTPException(400, "Only .txt, .csv, .md and .json files are supported")
    (agent.WORKSPACE / name).write_bytes(file.file.read())
    return {"files": agent.list_workspace_files()}


@app.post("/api/agent/stream")
def agent_stream(req: AgentRequest):
    def generate():
        try:
            for event in agent.run_agent(req.question, req.provider):
                yield f"data: {json.dumps(event)}\n\n"       # one event per reasoning step
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'text': str(e)})}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
