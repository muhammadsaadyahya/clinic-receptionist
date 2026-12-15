"""The real LLM: Groq, with a smaller model as fallback."""
import os

from langchain_groq import ChatGroq

from app.tools import TOOLS


def make_llm():
    def model(name):
        return ChatGroq(model=name, temperature=0, reasoning_effort="medium", max_tokens=1024,
                        timeout=12, max_retries=0).bind_tools(TOOLS)

    main = os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b"
    fallback = os.getenv("GROQ_FALLBACK_MODEL") or "openai/gpt-oss-20b"
    return model(main).with_fallbacks([model(fallback)])
