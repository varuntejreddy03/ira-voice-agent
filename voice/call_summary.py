"""
Call Summary — Auto-generates a short summary after each call ends.

Uses OpenAI (primary) or Gemini (fallback) to produce a 2-3 line summary:
- What the customer wanted
- What IRA offered/quoted
- Outcome (booked, interested, dropped, escalated)
"""

import os
import logging
import httpx

logger = logging.getLogger("ira.summary")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", os.getenv("openapikey", ""))
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

SUMMARY_PROMPT = """Summarize this StaffArc sales call in 3 lines (English):
Line 1: What customer wanted
Line 2: What was offered/quoted
Line 3: Outcome (booked/interested/dropped/escalated)
Keep it short, factual, no fluff."""


async def generate_call_summary(transcript: list[dict]) -> str:
    """Generate a short summary from call transcript."""
    if not transcript or len(transcript) < 2:
        return "Call too short to summarize."

    # Build compact transcript text
    lines = []
    for turn in transcript[-10:]:
        role = "Customer" if turn.get("role") == "user" else "IRA"
        content = str(turn.get("content", ""))[:100]
        if content.strip():
            lines.append(f"{role}: {content}")
    conversation_text = "\n".join(lines)

    async with httpx.AsyncClient(timeout=10.0) as client:
        # Try OpenAI
        if OPENAI_API_KEY:
            try:
                r = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"},
                    json={
                        "model": "gpt-4.1-nano",
                        "messages": [
                            {"role": "system", "content": SUMMARY_PROMPT},
                            {"role": "user", "content": conversation_text},
                        ],
                        "max_tokens": 100,
                    },
                )
                r.raise_for_status()
                return r.json()["choices"][0]["message"]["content"].strip()
            except Exception as e:
                logger.warning(f"OpenAI summary failed: {e}")

        # Fallback to Gemini
        if GEMINI_API_KEY:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={GEMINI_API_KEY}"
                r = await client.post(
                    url,
                    headers={"Content-Type": "application/json"},
                    json={
                        "system_instruction": {"parts": [{"text": SUMMARY_PROMPT}]},
                        "contents": [{"role": "user", "parts": [{"text": conversation_text}]}],
                        "generationConfig": {"maxOutputTokens": 100},
                    },
                )
                r.raise_for_status()
                return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            except Exception as e:
                logger.warning(f"Gemini summary failed: {e}")

    return "Summary unavailable (LLM offline)."
