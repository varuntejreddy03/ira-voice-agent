"""
IRA Voice Agent - Browser WebRTC entrypoint.

Signaling (/offer, PATCH /offer for ICE candidates) is handled by Pipecat's
own SmallWebRTCRequestHandler; voice/bot.py builds and runs the actual
STT -> LLM -> TTS pipeline once the WebRTC connection is ready.

Run: python voice/webrtc_server.py
Open: http://localhost:8090
"""

import os
import sys
import uuid
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

sys.path.insert(0, os.path.dirname(__file__))
import bot
import rate_limit
from session_store import get_all_calls, get_stats
from caller_memory import _load as load_callers, _callers
from pipecat.runner.types import SmallWebRTCRunnerArguments
from pipecat.runner.utils import create_transport
from pipecat.transports.base_transport import TransportParams
from pipecat.transports.smallwebrtc.connection import SmallWebRTCConnection
from pipecat.transports.smallwebrtc.request_handler import (
    SmallWebRTCPatchRequest,
    SmallWebRTCRequest,
    SmallWebRTCRequestHandler,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s — %(message)s")
logger = logging.getLogger("ira.webrtc")

webrtc_handler = SmallWebRTCRequestHandler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await bot.prerender_filler_audio()
    yield
    await webrtc_handler.close()


app = FastAPI(title="IRA WebRTC Voice Agent", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# Serve recordings folder
RECORDINGS_DIR = Path(__file__).parent.parent / "recordings"
RECORDINGS_DIR.mkdir(exist_ok=True)
app.mount("/recordings", StaticFiles(directory=str(RECORDINGS_DIR)), name="recordings")


@app.get("/")
async def index():
    return FileResponse(Path(__file__).parent / "webrtc_ui.html")


@app.get("/dashboard")
async def dashboard_page():
    return FileResponse(Path(__file__).parent / "dashboard.html")


@app.get("/api/stats")
async def api_stats():
    stats = get_stats()
    stats.update(rate_limit.get_status())
    return JSONResponse(stats)


@app.get("/api/calls")
async def api_calls():
    return JSONResponse(get_all_calls())


@app.get("/api/callers")
async def api_callers():
    load_callers()
    return JSONResponse(_callers)


@app.get("/api/recordings")
async def api_recordings():
    files = []
    for f in RECORDINGS_DIR.glob("*.wav"):
        files.append({"name": f.name, "size_kb": f.stat().st_size // 1024, "url": f"/recordings/{f.name}"})
    return JSONResponse(sorted(files, key=lambda x: x["name"], reverse=True))


async def _start_bot(runner_args: SmallWebRTCRunnerArguments, call_id: str):
    try:
        transport = await create_transport(
            runner_args,
            {"webrtc": lambda: TransportParams(audio_in_enabled=True, audio_out_enabled=True)},
        )
        await bot.run_bot(transport, call_id)
    finally:
        rate_limit.call_ended()


@app.post("/offer")
async def offer(request: SmallWebRTCRequest, background_tasks: BackgroundTasks, raw_request: Request):
    """WebRTC signaling endpoint: SDP offer in, SDP answer out."""
    client_ip = raw_request.client.host if raw_request.client else "unknown"

    # Rate limit check
    allowed, reason = rate_limit.check_rate_limit(client_ip)
    if not allowed:
        return JSONResponse({"error": reason}, status_code=429)

    call_id = str(uuid.uuid4())
    rate_limit.call_started(client_ip)

    async def on_connected(connection: SmallWebRTCConnection):
        runner_args = SmallWebRTCRunnerArguments(webrtc_connection=connection, session_id=call_id)
        background_tasks.add_task(_start_bot, runner_args, call_id)

    return await webrtc_handler.handle_web_request(
        request=request, webrtc_connection_callback=on_connected
    )


@app.patch("/offer")
async def ice_candidate(request: SmallWebRTCPatchRequest):
    """Handle trickled ICE candidates for an existing connection."""
    await webrtc_handler.handle_patch_request(request)
    return {"status": "success"}


if __name__ == "__main__":
    print("\n  IRA Voice Agent (Pure WebRTC)")
    print("  Open: http://localhost:8090\n")
    uvicorn.run(app, host="0.0.0.0", port=8090)
