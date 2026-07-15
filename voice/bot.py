"""
IRA Voice Agent - shared Pipecat pipeline.

Both the Exotel phone path (main.py) and the browser WebRTC path
(webrtc_server.py) build a transport, then hand it to run_bot() here. This is
the one place that wires STT -> LLM -> TTS, tool calling, barge-in, and the
filler-audio processor, so both call paths behave identically.
"""

import os
import sys
import asyncio
import logging

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import httpx
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    Frame,
    TTSAudioRawFrame,
    TTSSpeakFrame,
    TTSStartedFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.services.cartesia.tts import CartesiaTTSService, GenerationConfig
from pipecat.services.deepgram.stt import DeepgramSTTService
from pipecat.transcriptions.language import Language
from pipecat.transports.base_transport import BaseTransport
from pipecat.workers.runner import WorkerRunner

from custom_llm import IRALLMService
from session_store import save_call
from call_summary import generate_call_summary
from timeout import ConversationTimeoutProcessor
from caller_memory import get_caller_context, update_caller
from call_recording import CallRecorder

logger = logging.getLogger("ira.bot")

GREETING = "నమస్కారం సార్! StaffArc నుండి IRA మాట్లాడుతున్నాను. మీకు ఎలా help చేయగలను?"

SYSTEM_PROMPT = """You are IRA, the Telugu-speaking phone sales assistant for StaffArc, a digital agency in Hyderabad. You are on a live voice call and your replies are spoken aloud by a TTS engine, so:
- Reply in Telugu only (English technical/brand terms like "website", "Razorpay", "Google login" are fine inline).
- Keep every reply to ONE short sentence — phone callers lose patience with long answers.
- Never use emojis, bullet points, markdown, or any formatting that can't be spoken aloud.
- Address the caller as "సార్" naturally, not on every single sentence.

StaffArc pricing — never invent a price or feature that isn't listed here:
- Service Website: ₹5,000 — say "ఐదు వేలు"
- Product Website: ₹7,000 — say "ఏడు వేలు"
- Semi E-commerce (admin panel, promotions, product management, NO payment gateway): ₹15,000 — say "పదిహేను వేలు"
- Full E-commerce (Razorpay, Google login, order management, full product listing): ₹25,000 — say "ఇరవై ఐదు వేలు"
- Logo Design: ₹2,000 — say "రెండు వేలు"

Always speak prices as the Telugu words shown above, never as digits. The most common mistake is confusing Semi and Full e-commerce: Semi has NO payment gateway, Full has Razorpay + Google login + a complete order system. Never say ₹5,000 for full e-commerce — it is ₹25,000.

You have tools to check appointment slot availability, book a slot, and escalate the caller to a human StaffArc team member. When the caller asks to schedule a call/meeting, or asks to speak to a person, actually call the tool — don't just say you will."""

FILLER_PHRASE = os.getenv("FILLER_PHRASE", "హ్మ్మ్")
FILLER_DELAY_SECS = float(os.getenv("FILLER_DELAY_SECS", "0.6"))

_filler_pcm_cache: bytes | None = None


async def prerender_filler_audio() -> None:
    """Render the filler ("thinking") clip once at process startup and cache it.

    Pre-rendering means playing it back later is just pushing cached bytes,
    not waiting on a fresh TTS round-trip - the whole point of a filler is to
    mask LLM/TTS latency, not add more of it.
    """
    global _filler_pcm_cache
    if _filler_pcm_cache is not None:
        return
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://api.cartesia.ai/tts/bytes",
                headers={
                    "X-API-Key": os.getenv("CARTESIA_API_KEY", ""),
                    "Cartesia-Version": "2026-03-01",
                    "Content-Type": "application/json",
                },
                json={
                    "model_id": "sonic-3.5",
                    "transcript": FILLER_PHRASE,
                    "voice": {"mode": "id", "id": os.getenv("CARTESIA_VOICE_FEMALE")},
                    "language": "te",
                    "output_format": {
                        "container": "raw",
                        "encoding": "pcm_s16le",
                        "sample_rate": 8000,
                    },
                },
                timeout=8.0,
            )
            response.raise_for_status()
            _filler_pcm_cache = response.content
            logger.info(f"Filler audio pre-rendered ({len(_filler_pcm_cache)} bytes)")
    except Exception as e:
        logger.warning(f"Could not pre-render filler audio, filler disabled: {e}")
        _filler_pcm_cache = b""


class FillerAudioProcessor(FrameProcessor):
    """Plays a cached "thinking" clip if the bot hasn't started responding
    shortly after the caller stops talking, to mask LLM+TTS latency.

    Sits between tts and transport.output() so it sees both
    UserStoppedSpeakingFrame (from the input side, passed downstream through
    the whole pipeline) and the real TTS output frames it needs to cancel
    against.
    """

    def __init__(self, filler_pcm: bytes | None, sample_rate: int = 8000):
        super().__init__()
        self._filler_pcm = filler_pcm or None
        self._sample_rate = sample_rate
        self._pending_task = None

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)

        if isinstance(frame, UserStoppedSpeakingFrame) and self._filler_pcm:
            await self._cancel_pending()
            self._pending_task = self.create_task(self._maybe_play_filler(), name="filler_wait")
        elif isinstance(frame, (TTSStartedFrame, BotStartedSpeakingFrame, UserStartedSpeakingFrame)):
            await self._cancel_pending()

        await self.push_frame(frame, direction)

    async def _cancel_pending(self):
        if self._pending_task:
            task, self._pending_task = self._pending_task, None
            await self.cancel_task(task)

    async def _maybe_play_filler(self):
        await asyncio.sleep(FILLER_DELAY_SECS)
        await self.push_frame(
            TTSAudioRawFrame(audio=self._filler_pcm, sample_rate=self._sample_rate, num_channels=1)
        )
        self._pending_task = None


def _serializable_transcript(context: LLMContext) -> list[dict]:
    turns = []
    for msg in context.messages:
        if isinstance(msg, dict):
            turns.append({"role": msg.get("role", ""), "content": msg.get("content", "")})
    return turns


async def run_bot(transport: BaseTransport, call_id: str, caller_phone: str = "") -> None:
    """Run the IRA pipeline for one call. Blocks until the call ends."""
    logger.info(f"[{call_id}] Starting IRA pipeline (phone: {caller_phone or 'webrtc'})")

    # Inject repeat caller context into system prompt
    caller_context = get_caller_context(caller_phone) if caller_phone else ""
    system_prompt = SYSTEM_PROMPT + caller_context

    stt = DeepgramSTTService(
        api_key=os.getenv("DEEPGRAM_API_KEY"),
        sample_rate=8000,
        settings=DeepgramSTTService.Settings(
            model="nova-3",
            language=Language.TE,
            smart_format=True,
            punctuate=True,
            interim_results=True,
            utterance_end_ms=1500,
            endpointing=150,
        ),
    )

    tts = CartesiaTTSService(
        api_key=os.getenv("CARTESIA_API_KEY"),
        settings=CartesiaTTSService.Settings(
            voice=os.getenv("CARTESIA_VOICE_FEMALE"),
            model="sonic-3.5",
            language=Language.TE,
            generation_config=GenerationConfig(speed=1.05),
        ),
    )

    llm = IRALLMService(
        call_id=call_id,
        model=os.getenv("LLM_MODEL", "gpt-4.1-nano"),
        system_instruction=system_prompt,
    )

    context = LLMContext()
    user_aggregator, assistant_aggregator = LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(vad_analyzer=SileroVADAnalyzer()),
    )

    filler = FillerAudioProcessor(_filler_pcm_cache)
    timeout = ConversationTimeoutProcessor()
    recorder = CallRecorder(call_id)

    pipeline = Pipeline(
        [
            transport.input(),
            recorder,
            stt,
            user_aggregator,
            llm,
            tts,
            filler,
            timeout,
            transport.output(),
            assistant_aggregator,
        ]
    )

    worker = PipelineWorker(
        pipeline,
        params=PipelineParams(
            enable_metrics=True,
            enable_usage_metrics=True,
            audio_in_sample_rate=8000,
            audio_out_sample_rate=8000,
        ),
    )

    call_start = asyncio.get_event_loop().time()

    @transport.event_handler("on_client_connected")
    async def on_client_connected(transport, client):
        logger.info(f"[{call_id}] Client connected")
        await worker.queue_frames([TTSSpeakFrame(text=GREETING, append_to_context=True)])

    @transport.event_handler("on_client_disconnected")
    async def on_client_disconnected(transport, client):
        logger.info(f"[{call_id}] Client disconnected")
        await worker.cancel()

    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)
    await runner.run()

    duration = asyncio.get_event_loop().time() - call_start
    transcript = _serializable_transcript(context)

    # Save recording
    recording_path = await recorder.save()

    # Auto-generate call summary
    summary = await generate_call_summary(transcript)
    logger.info(f"[{call_id}] Summary: {summary}")

    # Update caller memory
    if caller_phone:
        update_caller(caller_phone, summary=summary)

    save_call(call_id, transcript, duration, summary=summary)
    logger.info(f"[{call_id}] Call ended | Duration: {duration:.1f}s | Turns: {len(transcript) // 2} | Recording: {recording_path}")
