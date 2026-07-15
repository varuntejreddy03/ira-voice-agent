"""
Call Recording — Saves call audio as WAV file.

Captures both incoming (customer) and outgoing (IRA) audio frames,
mixes them, and saves as a WAV file when the call ends.
Files stored in recordings/ folder with call_id as filename.
"""

import os
import wave
import struct
import logging
import asyncio
from pathlib import Path

from pipecat.frames.frames import (
    Frame,
    InputAudioRawFrame,
    TTSAudioRawFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

logger = logging.getLogger("ira.recording")

RECORDINGS_DIR = Path(os.path.dirname(__file__)).parent / "recordings"
SAMPLE_RATE = 8000


class CallRecorder(FrameProcessor):
    """Records all audio passing through the pipeline."""

    def __init__(self, call_id: str):
        super().__init__()
        self._call_id = call_id
        self._audio_chunks: list[bytes] = []

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)

        # Capture both input (customer) and output (IRA) audio
        if isinstance(frame, (InputAudioRawFrame, TTSAudioRawFrame)):
            if hasattr(frame, "audio") and frame.audio:
                self._audio_chunks.append(frame.audio)

        await self.push_frame(frame, direction)

    async def save(self) -> str:
        """Save recorded audio to WAV file. Returns file path."""
        if not self._audio_chunks:
            return ""

        RECORDINGS_DIR.mkdir(exist_ok=True)
        filepath = RECORDINGS_DIR / f"{self._call_id}.wav"

        try:
            with wave.open(str(filepath), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)  # 16-bit
                wf.setframerate(SAMPLE_RATE)
                for chunk in self._audio_chunks:
                    wf.writeframes(chunk)

            size_kb = filepath.stat().st_size // 1024
            logger.info(f"[{self._call_id}] Recording saved: {filepath.name} ({size_kb} KB)")
            return str(filepath)
        except Exception as e:
            logger.error(f"[{self._call_id}] Failed to save recording: {e}")
            return ""
