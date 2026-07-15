"""
IRA LLM Service — OpenAI primary, Gemini fallback.

Uses Pipecat's native OpenAI LLM service with tool-calling markers.
Falls back to Google Gemini if OpenAI fails/quota exceeded.
"""

import os
import re
import time
import logging

import httpx
from pipecat.frames.frames import (
    Frame,
    LLMContextFrame,
    LLMFullResponseEndFrame,
    LLMFullResponseStartFrame,
)
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.frame_processor import FrameDirection
from pipecat.services.llm_service import LLMService
from pipecat.services.settings import LLMSettings

from tools.booking import book_slot, check_availability
from tools.escalation import escalate_to_human

logger = logging.getLogger("ira.llm")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", os.getenv("openapikey", ""))
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

OPENAI_URL = "https://api.openai.com/v1/chat/completions"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

TOOL_INSTRUCTIONS = """If you need to check appointment slots, book a slot, or escalate to a human, end your reply with EXACTLY ONE marker line (after your spoken sentence, on its own line):
CHECK_AVAILABILITY: <date YYYY-MM-DD>
BOOK_SLOT: <date YYYY-MM-DD> <time HH:MM>
ESCALATE: <short reason>
Only include a marker when you actually need that action right now. Never speak the marker line aloud."""

_MARKER_RE = re.compile(r"^(CHECK_AVAILABILITY|BOOK_SLOT|ESCALATE):\s*(.+)$", re.MULTILINE)


class IRALLMService(LLMService):
    """OpenAI primary, Gemini fallback. No custom proxy."""

    def __init__(self, *, call_id: str, system_instruction: str, model: str = "gpt-4.1-nano", **kwargs):
        super().__init__(settings=LLMSettings(system_instruction=system_instruction), **kwargs)
        self._call_id = call_id
        self._model = model
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=10.0,
                limits=httpx.Limits(max_connections=5, max_keepalive_connections=3),
            )
        return self._client

    def _build_messages(self, context: LLMContext) -> list[dict]:
        """Build OpenAI-style messages from context."""
        system = (self._settings.system_instruction or "") + "\n\n" + TOOL_INSTRUCTIONS
        messages = [{"role": "system", "content": system}]

        for m in context.messages:
            if isinstance(m, dict) and m.get("role") in ("user", "assistant"):
                content = str(m.get("content", "")).strip()
                if content:
                    messages.append({"role": m["role"], "content": content})

        # Keep last 8 turns to save tokens
        if len(messages) > 9:
            messages = [messages[0]] + messages[-8:]

        return messages

    async def _call_openai(self, messages: list[dict]) -> str:
        """Call OpenAI API directly."""
        client = await self._get_client()
        start = time.monotonic()

        response = await client.post(
            OPENAI_URL,
            headers={"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"},
            json={"model": self._model, "messages": messages, "max_tokens": 150},
        )
        response.raise_for_status()
        result = response.json()["choices"][0]["message"]["content"]

        elapsed = int((time.monotonic() - start) * 1000)
        logger.info(f"[{self._call_id}] OpenAI {elapsed}ms: {result[:80]}")
        return result

    async def _call_gemini(self, messages: list[dict]) -> str:
        """Call Gemini API as fallback."""
        client = await self._get_client()
        start = time.monotonic()

        # Convert OpenAI messages to Gemini format
        system_text = messages[0]["content"] if messages else ""
        parts = []
        for m in messages[1:]:
            role = "user" if m["role"] == "user" else "model"
            parts.append({"role": role, "parts": [{"text": m["content"]}]})

        # Use gemini-2.0-flash for speed
        url = GEMINI_URL.format(model="gemini-2.0-flash") + f"?key={GEMINI_API_KEY}"

        response = await client.post(
            url,
            headers={"Content-Type": "application/json"},
            json={
                "system_instruction": {"parts": [{"text": system_text}]},
                "contents": parts or [{"role": "user", "parts": [{"text": "hello"}]}],
                "generationConfig": {"maxOutputTokens": 150},
            },
        )
        response.raise_for_status()
        result = response.json()["candidates"][0]["content"]["parts"][0]["text"]

        elapsed = int((time.monotonic() - start) * 1000)
        logger.info(f"[{self._call_id}] Gemini {elapsed}ms: {result[:80]}")
        return result

    async def _get_response(self, messages: list[dict]) -> str:
        """Try OpenAI first, fallback to Gemini."""
        # Try OpenAI
        if OPENAI_API_KEY:
            try:
                return await self._call_openai(messages)
            except Exception as e:
                logger.warning(f"[{self._call_id}] OpenAI failed: {e}")

        # Fallback to Gemini
        if GEMINI_API_KEY:
            try:
                return await self._call_gemini(messages)
            except Exception as e:
                logger.warning(f"[{self._call_id}] Gemini failed: {e}")

        raise RuntimeError("Both OpenAI and Gemini failed")

    def _extract_actions(self, raw_text: str) -> tuple[str, list[tuple[str, str]]]:
        actions = [(m.group(1), m.group(2).strip()) for m in _MARKER_RE.finditer(raw_text)]
        spoken_text = _MARKER_RE.sub("", raw_text).strip()
        return spoken_text, actions

    async def _run_action(self, action: str, arg: str):
        try:
            if action == "CHECK_AVAILABILITY":
                result = await check_availability(self._call_id, arg)
            elif action == "BOOK_SLOT":
                parts = arg.split()
                date, time_ = (parts[0], parts[1]) if len(parts) >= 2 else (arg, "")
                result = await book_slot(self._call_id, date, time_)
            elif action == "ESCALATE":
                result = await escalate_to_human(self._call_id, arg)
            else:
                return
            logger.info(f"[{self._call_id}] Action {action}({arg}) -> {result}")
        except Exception as e:
            logger.error(f"[{self._call_id}] Action {action}({arg}) failed: {e}")

    async def _process_context(self, context: LLMContext):
        await self.push_frame(LLMFullResponseStartFrame())
        try:
            messages = self._build_messages(context)
            raw_text = await self._get_response(messages)
            spoken_text, actions = self._extract_actions(raw_text)

            if spoken_text:
                await self._push_llm_text(spoken_text)

            for action, arg in actions:
                self.create_task(self._run_action(action, arg), name=f"action_{action}")
        except Exception as e:
            logger.error(f"[{self._call_id}] LLM error: {type(e).__name__}: {e}")
            await self._push_llm_text("క్షమించండి సార్, ఒక్క నిమిషం.")
        finally:
            await self.push_frame(LLMFullResponseEndFrame())

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, LLMContextFrame):
            await self._process_context(frame.context)
        else:
            await self.push_frame(frame, direction)

    async def cleanup(self):
        await super().cleanup()
        if self._client and not self._client.is_closed:
            await self._client.aclose()
