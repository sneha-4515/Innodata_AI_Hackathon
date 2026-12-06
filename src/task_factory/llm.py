"""LLM client wrapper supporting Google Gemini (default) and OpenAI structured JSON outputs."""

from __future__ import annotations

import json
import os
from typing import Any, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

DEFAULT_MODEL = "gemini-3.5-flash-lite"


class LLMClient:
    """Unified structured-JSON client for Gemini (google-genai) and OpenAI."""

    def __init__(self, model: str | None = None):
        self.model = model or os.environ.get("TASK_FACTORY_MODEL", DEFAULT_MODEL)
        self.is_gemini = self.model.startswith("gemini")

        if self.is_gemini:
            from google import genai

            api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
            if not api_key:
                raise RuntimeError(
                    "GEMINI_API_KEY (or GOOGLE_API_KEY) environment variable is required "
                    f"for Gemini model {self.model!r}."
                )
            self._gemini_client = genai.Client(api_key=api_key)
        else:
            from openai import OpenAI

            api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("OPEN_API_KEY")
            if not api_key:
                raise RuntimeError(
                    f"OPENAI_API_KEY environment variable is required for OpenAI model {self.model!r}."
                )
            self._openai_client = OpenAI(api_key=api_key)

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: type[T],
        temperature: float = 0.2,
    ) -> T:
        """Call the configured model and parse the JSON response into a Pydantic model."""
        if self.is_gemini:
            from google.genai import types

            response = self._gemini_client.models.generate_content(
                model=self.model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=temperature,
                    response_mime_type="application/json",
                    response_schema=schema,
                ),
            )
            content = response.text
            if not content:
                raise RuntimeError("Gemini model returned empty response.")
            data: Any = json.loads(content)
            return schema.model_validate(data)

        schema_json = json.dumps(schema.model_json_schema(), indent=2)
        full_system = (
            f"{system_prompt}\n\n"
            "You MUST respond with a valid JSON object matching this JSON Schema:\n"
            f"{schema_json}\n"
            "Do not wrap the JSON in markdown fences or add commentary outside the JSON."
        )
        response = self._openai_client.chat.completions.create(
            model=self.model,
            temperature=temperature,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": full_system},
                {"role": "user", "content": user_prompt},
            ],
        )
        content = response.choices[0].message.content
        if not content:
            raise RuntimeError("OpenAI model returned empty response.")
        data = json.loads(content)
        return schema.model_validate(data)
