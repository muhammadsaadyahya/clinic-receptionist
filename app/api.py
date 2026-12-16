"""The web address n8n talks to. It only receives messages and returns replies.

Start it with: .venv\\Scripts\\python.exe -m uvicorn app.api:start --factory --port 8000
"""
import os
import secrets
import sqlite3
from typing import Annotated, Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Form, Header, HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.voice import MAX_BYTES


class Sender(BaseModel):
    """The part of the common format that text and voice share."""
    model_config = ConfigDict(coerce_numbers_to_str=True)  # Telegram ids are numbers
    channel: Literal["whatsapp", "telegram"]
    user_id: str = Field(min_length=1, max_length=64)
    message_id: str = Field(min_length=1, max_length=200)


class Message(Sender):
    """The common format. It looks the same whichever app the patient used."""
    text: str | None = Field(default=None, max_length=5000)


class VoiceMessage(Sender):
    audio: UploadFile


class Reply(BaseModel):
    reply: str | None  # None means: send nothing


def create_app(bot, secret: str) -> FastAPI:
    if len(secret) < 32:
        raise RuntimeError("API_SECRET in .env must be at least 32 characters.")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def only_n8n(x_api_secret: str = Header(default="")):
        if not secrets.compare_digest(x_api_secret.encode(), secret.encode()):
            raise HTTPException(401, "Wrong or missing secret")

    @app.exception_handler(RequestValidationError)
    def bad_request(request, error):
        # FastAPI's normal error repeats the input, which could contain the patient's words.
        return JSONResponse({"bad_fields": [".".join(map(str, e["loc"])) for e in error.errors()]}, 422)

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.post("/messages", dependencies=[Depends(only_n8n)])
    def messages(message: Message) -> Reply:
        return Reply(reply=bot.handle(message.channel, message.user_id, message.message_id, message.text))

    @app.post("/voice", dependencies=[Depends(only_n8n)])
    def voice(message: Annotated[VoiceMessage, Form(media_type="multipart/form-data")]) -> Reply:
        audio = message.audio.file.read(MAX_BYTES + 1)
        return Reply(reply=bot.handle(message.channel, message.user_id, message.message_id, None, audio))

    return app


def start() -> FastAPI:
    """Build the real app, with the real LLM and database."""
    from langgraph.checkpoint.sqlite import SqliteSaver

    from app.db import Database
    from app.llm import make_llm
    from app.receptionist import Receptionist
    from app.voice import Transcriber, groq_whisper

    load_dotenv()
    memory = SqliteSaver(sqlite3.connect("data/conversations.db", check_same_thread=False))
    db = Database("data/clinic.db")
    bot = Receptionist(make_llm(), db, memory, transcriber=Transcriber(db, groq_whisper()))
    return create_app(bot, os.getenv("API_SECRET", ""))
