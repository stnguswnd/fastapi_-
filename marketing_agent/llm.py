from __future__ import annotations

from marketing_agent.config import get_settings


class LLMClient:
    """Small adapter. Uses OpenAI when configured, otherwise returns deterministic text."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._client = None
        if self.settings.openai_api_key:
            try:
                from openai import OpenAI

                self._client = OpenAI(api_key=self.settings.openai_api_key)
            except Exception:
                self._client = None

    def complete(self, system: str, user: str) -> str:
        if self._client is None:
            return ""
        resp = self._client.chat.completions.create(
            model=self.settings.openai_model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.2,
        )
        return resp.choices[0].message.content or ""

    def embed(self, text: str) -> list[float] | None:
        if self._client is None:
            return None
        resp = self._client.embeddings.create(model=self.settings.embedding_model, input=text)
        return list(resp.data[0].embedding)
