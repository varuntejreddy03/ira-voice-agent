# PROMPT: Build Full Dashboard for IRA Voice Agent

## What is IRA?
IRA is a Telugu-speaking AI voice sales agent for StaffArc (Digital Agency, Hyderabad). It handles phone calls (Exotel) and browser calls (WebRTC) to sell websites, book appointments, and escalate to humans.

## Backend API Endpoints (Already Built — FastAPI at localhost:8090)

```
GET  /api/stats        → {total_calls, total_duration_minutes, avg_turns_per_call, active_calls, max_concurrent, last_call}
GET  /api/calls        → [{call_sid, timestamp, duration_seconds, turns, summary, transcript: [{role, content}]}]
GET  /api/callers      → {phone: {call_count, first_call, last_call, last_summary, interested_in}}
GET  /api/recordings   → [{name, size_kb, url}]
GET  /recordings/*.wav → static audio files
POST /offer            → WebRTC signaling (SDP offer/answer)
PATCH /offer           → ICE candidates
```

## StaffArc Services (IRA sells these)
- Service Website: ₹5,000
- Product Website: ₹7,000
- Semi E-commerce: ₹15,000
- Full E-commerce: ₹25,000
- Logo Design: ₹2,000

## What to Build

Build a **single-page dashboard** (HTML + CSS + JS, no framework needed) with these pages/sections:

### Page 1: Overview Dashboard
- **Stats cards row**: Total Calls, Total Duration, Avg Turns/Call, Active Calls Now, Conversion Rate, Revenue Generated
- **Call volume chart**: Calls per day (last 7 days) — bar chart
- **Peak hours heatmap**: Which hours get most calls
- **Service interest breakdown**: Pie chart showing which services customers ask about most
- **Live status indicator**: Green dot if agent is available, red if at max capacity
- **Recent activity feed**: Last 10 events (call started, call ended, booking made, escalation)

### Page 2: Call History
- **Searchable/filterable table** of all calls
- Columns: Date/Time, Phone, Duration, Turns, Summary, Outcome (interested/booked/dropped/escalated), Recording (play button)
- **Click a row** → expands to show full transcript (customer messages in blue, IRA in purple)
- **Export button** → download as CSV
- **Filter by**: date range, outcome, duration (short/medium/long)

### Page 3: Caller CRM
- **All known callers** with:
  - Phone number
  - Total calls made
  - First & last call date
  - What they're interested in
  - Last conversation summary
  - Status badge: New / Returning / Hot Lead / Converted / Lost
- **Click a caller** → shows all their call history + timeline
- **Add notes** field (manual notes by team)
- **Tag system**: tag callers as "hot lead", "price shopper", "ready to buy", etc.

### Page 4: Recordings
- **Grid/list of all recordings** with:
  - Call ID, date, duration, file size
  - Inline audio player (waveform visualization if possible)
  - Download button
  - Associated transcript shown alongside
- **Sort by**: date, duration, size

### Page 5: Live Call
- **Big mic button** to start WebRTC call with IRA
- **Live waveform** showing audio activity
- **Real-time transcript** appearing as conversation happens
- **Call timer** showing duration
- **End call button**
- **Status indicators**: Connecting → Connected → IRA Speaking → Listening → Call Ended

### Page 6: Analytics
- **Conversion funnel**: Calls → Interested → Quoted → Booked → Paid
- **Average response time** (how fast IRA replies)
- **Most asked questions** (word cloud or list)
- **Service popularity**: Which services get most inquiries
- **Call duration distribution**: histogram
- **Drop-off analysis**: At what point do customers hang up
- **Daily/weekly/monthly trends**
- **Cost analysis**: API costs per call (Deepgram + LLM + Cartesia)

### Page 7: Settings
- **API Status**: Show green/red for each service (Deepgram, Cartesia, OpenAI, Exotel)
- **Rate Limits**: Current config (max concurrent, max per IP)
- **Timeout Config**: Current silence timeout value
- **Voice Settings**: Current TTS voice, speed, filler phrase
- **System Prompt**: Show/edit the IRA system prompt
- **Pricing Table**: Show/edit StaffArc service prices

### Page 8: Bookings
- **Calendar view** of all booked appointments
- **Upcoming bookings** list with customer phone, date, time, service interested in
- **Booking status**: Confirmed / Pending / Cancelled / Completed
- **Click booking** → shows the call that led to it

## Design Requirements

- **Dark sidebar** with navigation icons + labels
- **Light main content area**
- **Color scheme**: Purple (#6c5ce7) primary, green (#00b894) success, clean whites
- **Responsive**: Works on desktop and tablet
- **Modern UI**: Rounded cards, subtle shadows, clean typography
- **No external dependencies**: Pure HTML/CSS/JS (or include CDN links for charts like Chart.js)
- **Auto-refresh**: Dashboard stats refresh every 30 seconds
- **Loading states**: Show skeleton/spinner while data loads
- **Empty states**: Nice messages when no data ("No calls yet — start your first call!")

## Technical Notes

- All data comes from the API endpoints listed above
- WebRTC call uses POST /offer (send {sdp, type}) → get back {sdp, type, pc_id}
- ICE candidates sent via PATCH /offer with {pc_id, candidates: [...]}
- Audio playback from /recordings/filename.wav
- Transcript format: [{role: "user"|"assistant", content: "text"}]
- Caller data keyed by phone number
- Stats are computed server-side

## File Output
- Single `dashboard.html` file (all CSS + JS inline)
- OR if too large: `dashboard.html` + `dashboard.css` + `dashboard.js`
- Place in `voice/` folder alongside existing files

## Tone
- Professional but not boring
- StaffArc branding (purple gradient, clean)
- Telugu text should render properly (Unicode)
- Numbers in Indian format (₹25,000 not $25,000)
