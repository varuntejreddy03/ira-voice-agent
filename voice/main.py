"""
IRA Voice Server - Exotel phone call entrypoint.

The STT -> LLM -> TTS pipeline lives in voice/bot.py, shared with the browser
WebRTC path (webrtc_server.py); this file only owns the Exotel-specific glue:
the ExoML webhook response and accepting the bidirectional media WebSocket.
"""

import os
import sys
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket
from fastapi.responses import JSONResponse, Response
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bot
from pipecat.runner.types import WebSocketRunnerArguments
from pipecat.runner.utils import create_transport
from pipecat.transports.websocket.fastapi import FastAPIWebsocketParams
from session_store import get_all_calls, get_stats

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s — %(message)s'
)
logger = logging.getLogger('ira.voice')

# Suppress noisy HTTP logs
logging.getLogger('httpx').setLevel(logging.WARNING)
logging.getLogger('httpcore').setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info('IRA Voice Server starting...')
    await bot.prerender_filler_audio()
    yield
    logger.info('IRA Voice Server shutting down...')


app = FastAPI(title='IRA Voice Server', lifespan=lifespan)


@app.get('/health')
async def health():
    stats = get_stats()
    return JSONResponse({'status': 'ok', 'service': 'ira-voice', **stats})


@app.get('/calls')
async def list_calls():
    """View all call transcripts."""
    return JSONResponse(get_all_calls())


@app.get('/exotel-app')
async def exotel_app(CallSid: str = '', From: str = ''):
    domain = os.getenv('DOMAIN', 'localhost')
    ws_url = f"wss://{domain}/ws/{CallSid}?phone={From}"
    exoml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="{ws_url}" bidirectional="true">
            <Parameter name="call_sid" value="{CallSid}"/>
            <Parameter name="from" value="{From}"/>
        </Stream>
    </Connect>
</Response>"""
    return Response(content=exoml, media_type='application/xml')


@app.websocket('/ws/{call_sid}')
async def voice_websocket(websocket: WebSocket, call_sid: str, phone: str = ''):
    await websocket.accept()
    logger.info(f'\n{"="*60}')
    logger.info(f'  CALL STARTED: {call_sid} | Phone: {phone}')
    logger.info(f'{"="*60}')

    runner_args = WebSocketRunnerArguments(websocket=websocket, session_id=call_sid)
    transport = await create_transport(
        runner_args,
        {
            "exotel": lambda: FastAPIWebsocketParams(audio_in_enabled=True, audio_out_enabled=True),
        },
    )

    try:
        await bot.run_bot(transport, call_sid, caller_phone=phone)
    except Exception as e:
        logger.error(f'[{call_sid}] Pipeline error: {e}')
