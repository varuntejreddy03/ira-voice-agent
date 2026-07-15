# IRA — AI Voice Sales Agent for StaffArc

Real-time Telugu-speaking AI voice agent that handles sales calls for StaffArc (Digital Agency, Hyderabad). Supports both phone calls (Exotel) and browser-based WebRTC calls.

## Architecture

```
┌─────────────┐     ┌──────────────────────────────────────────────┐
│  Phone Call  │────▶│  main.py (Exotel WebSocket)                  │
│  (Exotel)   │     │                                              │
└─────────────┘     │         ┌─────────────────────┐              │
                    │         │      bot.py          │              │
┌─────────────┐     │         │  (Shared Pipeline)   │              │
│  Browser     │────▶│         │                     │              │
│  (WebRTC)   │     │  webrtc_server.py              │              │
└─────────────┘     │         │  Deepgram STT        │              │
                    │         │  → Custom LLM        │              │
                    │         │  → Cartesia TTS      │              │
                    │         │  → Filler Audio      │              │
                    │         └─────────────────────┘              │
                    └──────────────────────────────────────────────┘
```

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Framework | Pipecat AI 1.5.0 |
| STT | Deepgram Nova-3 (Telugu) |
| LLM | GPT-4.1-nano via StaffArc proxy (OpenAI fallback) |
| TTS | Cartesia Sonic 3.5 (Telugu, 8kHz) |
| VAD | Silero Voice Activity Detection |
| Telephony | Exotel Bidirectional WebSocket |
| Web Calls | WebRTC (Pipecat SmallWebRTC) |
| Server | FastAPI + Uvicorn |

## Features

- **Real-time voice conversation** in Telugu
- **Dual transport** — same AI pipeline for phone & browser calls
- **Filler audio** — plays "హ్మ్మ్" while thinking (masks latency)
- **Barge-in** — customer can interrupt mid-sentence
- **Smart turn detection** — Silero VAD + Deepgram endpointing
- **Tool calling** — appointment booking, human escalation, notifications
- **Auto fallback** — OpenAI direct if proxy is down
- **Call recording** — saves WAV audio file per call
- **Call summary** — auto-generates 3-line summary after each call
- **Repeat caller detection** — remembers past callers by phone number
- **Conversation timeout** — auto-hangup after 60s silence (saves cost)
- **Rate limiting** — max 5 concurrent calls, 10/IP/hour (prevents abuse)
- **Call logging** — transcripts saved per session

## Project Structure

```
ira/
├── voice/
│   ├── bot.py              # Core pipeline (STT → LLM → TTS + filler + timeout + recording)
│   ├── custom_llm.py       # LLM service (StaffArc proxy + OpenAI fallback)
│   ├── main.py             # Exotel phone call entrypoint
│   ├── webrtc_server.py    # Browser WebRTC entrypoint
│   ├── webrtc_ui.html      # Browser call UI
│   ├── session_store.py    # Call transcript storage
│   ├── call_summary.py     # Auto-generates call summary via LLM
│   ├── call_recording.py   # Saves call audio as WAV
│   ├── caller_memory.py    # Repeat caller detection & context
│   ├── timeout.py          # Auto-hangup on prolonged silence
│   ├── rate_limit.py       # Concurrent call & per-IP rate limiting
│   └── tools/
│       ├── booking.py      # Appointment slot checking & booking
│       ├── escalation.py   # Human handoff + Telegram alerts
│       └── notifications.py # Email & SMS (placeholder)
├── backend/                # Django admin & call management
├── recordings/             # Saved call audio files (auto-created)
├── .env                    # API keys & configuration
├── .env.example            # Template for environment variables
└── requirements.txt        # Python dependencies
```

## Quick Start

```bash
# 1. Create virtual environment
python -m venv venv
venv\Scripts\Activate.ps1    # Windows
# source venv/bin/activate   # Linux/Mac

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure API keys
cp .env.example .env
# Edit .env with your keys

# 4. Run (Browser WebRTC)
python voice/webrtc_server.py
# Open http://localhost:8090

# 5. Run (Exotel Phone)
uvicorn voice.main:app --host 0.0.0.0 --port 8000
```

## API Keys Required

- **Deepgram** — Speech-to-Text (Nova-3, Telugu)
- **Cartesia** — Text-to-Speech (Sonic 3.5, Telugu voices)
- **OpenAI** — LLM fallback (gpt-4.1-nano)
- **Exotel** — Phone call routing (production)

## How It Works

1. Customer speaks → audio streams to **Deepgram STT**
2. Telugu transcript → sent to **LLM** (1 short sentence reply)
3. LLM response → **Cartesia TTS** generates Telugu speech
4. Audio streams back to customer in real-time
5. If LLM is slow → **filler audio** ("హ్మ్మ్") plays to mask latency
6. If customer interrupts → pipeline stops immediately (barge-in)

## StaffArc Services & Pricing

| Service | Price |
|---------|-------|
| Service Website | ₹5,000 |
| Product Website | ₹7,000 |
| Semi E-commerce | ₹15,000 |
| Full E-commerce | ₹25,000 |
| Logo Design | ₹2,000 |

## Roadmap — Planned Features

### 1. Custom API Tool Calling (Agent → Backend)
IRA can call any business API mid-conversation — booking appointments, checking availability, fetching order status, etc. The agent decides *when* to call which API based on conversation context.

```
Customer: "Tomorrow 3pm slot available aa?"
   ↓
IRA (internally): calls GET /api/slots?date=2026-07-16&time=15:00
   ↓
API returns: {"available": true}
   ↓
IRA: "Available undi sir, book cheyamantara?"
   ↓
Customer: "Yes"
   ↓
IRA (internally): calls POST /api/bookings {date, time, phone}
   ↓
IRA: "Done sir, tomorrow 3pm ki confirmed."
```

**Supported actions:**
- Check slot availability
- Book appointments
- Cancel/reschedule bookings
- Fetch pricing & package details
- Send confirmation SMS/email
- Any custom REST API endpoint

### 2. Live Human Handoff (AI → Real Person)
When the customer asks to speak to a human, or the conversation needs escalation:

```
Customer: "Manager tho matladali"
   ↓
IRA: "Sure sir, oka moment — connect chestunnanu."
   ↓
[System]: Transfers call to available human agent
[System]: Sends Telegram alert to team
[System]: Passes full conversation context to human
```

**How it works:**
- IRA detects escalation intent (explicit request or repeated confusion)
- Sends Telegram/WhatsApp alert to StaffArc team with call summary
- On Exotel: warm-transfers the live call to a human number
- On WebRTC: notifies team + customer gets callback within minutes
- Full transcript is passed so human has complete context

### 3. Multi-Agent Support (Planned)
- Multiple IRA instances handling concurrent calls
- Shared booking database to prevent double-booking
- Call queue management during peak hours

### 4. Analytics Dashboard (Planned)
- Call duration, conversion rates, common questions
- Which services get most inquiries
- Drop-off points in conversation flow
