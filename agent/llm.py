"""
llm.py - the "brain" connection.

Every provider we support (Groq, Google Gemini, OpenAI, a local Ollama) speaks the
same "OpenAI-compatible" chat API, so one small class can talk to all of them.
Settings come from the .env file (see .env.example).
"""
import os
import time

from dotenv import load_dotenv

load_dotenv()

# provider name -> (API web address, suggested model)
PROVIDERS = {
    "groq": ("https://api.groq.com/openai/v1", "openai/gpt-oss-120b"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", ""),
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini"),
    "ollama": ("http://localhost:11434/v1", "llama3.1"),
}


def get_settings():
    """Read provider, key and model from the environment / .env file."""
    provider = os.getenv("PROVIDER", "groq").strip().lower()
    base_url, default_model = PROVIDERS.get(provider, PROVIDERS["groq"])
    api_key = os.getenv("API_KEY", "").strip()
    if provider == "ollama" and not api_key:
        api_key = "ollama"  # Ollama runs locally and ignores the key
    model = os.getenv("MODEL", "").strip() or default_model
    return {"provider": provider, "base_url": base_url, "api_key": api_key, "model": model}


def is_configured():
    """True when we have what we need to call a real AI model."""
    s = get_settings()
    return bool(s["api_key"]) and bool(s["model"]) and not s["api_key"].startswith("paste-")


class LLM:
    """A thin wrapper around the OpenAI-compatible chat API."""

    def __init__(self):
        from openai import OpenAI  # imported here so demo mode works without it configured

        s = get_settings()
        if not is_configured():
            raise RuntimeError(
                "No AI model configured. Open the .env file, set PROVIDER, API_KEY and MODEL "
                "(see README.md), or use Demo mode."
            )
        self.provider = s["provider"]
        self.model = s["model"]
        # max_retries: the library automatically waits and retries when the free tier
        # says "too many requests" (HTTP 429). Free tiers have per-minute limits.
        self.client = OpenAI(api_key=s["api_key"], base_url=s["base_url"], max_retries=8, timeout=120)
        self.calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0

    def chat(self, messages, tools=None, temperature=0.0):
        """Send the conversation to the model and return its reply message."""
        kwargs = {"model": self.model, "messages": messages, "temperature": temperature}
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        start = time.time()
        response = self.client.chat.completions.create(**kwargs)
        self.calls += 1
        if getattr(response, "usage", None):
            self.prompt_tokens += response.usage.prompt_tokens or 0
            self.completion_tokens += response.usage.completion_tokens or 0
        self.last_seconds = time.time() - start
        return response.choices[0].message

    def usage(self):
        return {
            "model": f"{self.provider} / {self.model}",
            "llm_calls": self.calls,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
        }
