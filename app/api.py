"""The web address n8n talks to. It only receives messages and returns replies.

Start it with: .venv\\Scripts\\python.exe -m uvicorn app.api:start --factory --port 8000
"""
import os
import secrets
import sqlite3
from typing import Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field


class Message(BaseModel):
    """The common format. It looks the same whichever app the patient used."""
    model_config = ConfigDict(coerce_numbers_to_str=True)  # Telegram ids are numbers
    channel: Literal["whatsapp", "telegram"]
    user_id: str = Field(min_length=1, max_length=64)
    message_id: str = Field(min_length=1, max_length=200)
    text: str | None = Field(default=None, max_length=5000)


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

    return app


def start() -> FastAPI:
    """Build the real app, with the real LLM and database."""
    from langgraph.checkpoint.sqlite import SqliteSaver

    from app.db import Database
    from app.llm import make_llm
    from app.receptionist import Receptionist

    load_dotenv()
    memory = SqliteSaver(sqlite3.connect("data/conversations.db", check_same_thread=False))
    bot = Receptionist(make_llm(), Database("data/clinic.db"), memory)
    return create_app(bot, os.getenv("API_SECRET", ""))
