"""
Conversation Timeout — Auto-ends call after prolonged silence.

If no one speaks for TIMEOUT_SECS (default 60s), IRA says goodbye and hangs up.
Saves API costs and frees up resources from abandoned calls.
"""

import os
import asyncio
import logging

from pipecat.frames.frames import (
    EndFrame,
    Frame,
    TTSSpeakFrame,
    UserStartedSpeakingFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

logger = logging.getLogger("ira.timeout")

TIMEOUT_SECS = int(os.getenv("CALL_TIMEOUT_SECS", "60"))
GOODBYE_MSG = "సార్, మీరు ఏమీ చెప్పలేదు. మీకు ఏదైనా help కావాలంటే మళ్ళీ call చేయండి. ధన్యవాదాలు!"


class ConversationTimeoutProcessor(FrameProcessor):
    """Ends the call if silence exceeds TIMEOUT_SECS."""

    def __init__(self, timeout_secs: int = TIMEOUT_SECS):
        super().__init__()
        self._timeout = timeout_secs
        self._timer_task = None

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)

        if isinstance(frame, UserStartedSpeakingFrame):
            await self._cancel_timer()
        elif isinstance(frame, UserStoppedSpeakingFrame):
            await self._reset_timer()

        await self.push_frame(frame, direction)

    async def _reset_timer(self):
        await self._cancel_timer()
        self._timer_task = self.create_task(self._timeout_handler(), name="call_timeout")

    async def _cancel_timer(self):
        if self._timer_task:
            task, self._timer_task = self._timer_task, None
            await self.cancel_task(task)

    async def _timeout_handler(self):
        await asyncio.sleep(self._timeout)
        logger.info("Call timeout — no speech detected, ending call")
        await self.push_frame(TTSSpeakFrame(text=GOODBYE_MSG))
        await asyncio.sleep(4)  # Let goodbye play
        await self.push_frame(EndFrame())
        self._timer_task = None
