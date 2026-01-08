# LiveKit Realtime Voice Agent

A voice AI assistant powered by OpenAI's Realtime API and LiveKit, with telephony support for outbound calls via Twilio.

## Setup

### 1. Install the LiveKit CLI

```bash
winget install LiveKit.LiveKitCLI
```

### 2. Authenticate with LiveKit Cloud

```bash
lk cloud auth
```

### 3. Create `.env.local` file

Run the following command to load your LiveKit Cloud API keys:

```bash
lk app env -w
```

Then add your OpenAI API key to the `.env.local` file:

```
LIVEKIT_API_KEY=your_livekit_api_key
LIVEKIT_API_SECRET=your_livekit_api_secret
LIVEKIT_URL=wss://your-project.livekit.cloud
OPENAI_API_KEY=your_openai_api_key
```

Get your OpenAI API key from: https://platform.openai.com/account/api-keys

### 4. Download model files

```bash
uv run agent.py download-files
```

## Running the Agent

### Development mode (connects to LiveKit Cloud)

```bash
uv run agent.py dev
```

### Production mode

```bash
uv run agent.py start
```

## Testing

Use the [LiveKit Agents Playground](https://agents-playground.livekit.io/) to speak with your agent.

## Making Outbound Calls

### Option 1: Using the API (Recommended)

Start the API server:

```bash
uv run api.py
```

Make a call via HTTP:

```bash
curl -X POST http://localhost:8000/call \
  -H "Content-Type: application/json" \
  -d '{"phone_number": "+14155551234"}'
```

API Endpoints:
- `POST /call` - Make an outbound call
- `GET /calls` - List active calls
- `GET /call/{room_name}` - Get call info
- `DELETE /call/{room_name}` - End a call
- `GET /docs` - Interactive API documentation

### Option 2: Using the CLI

```bash
uv run make_call.py +14155551234
```

The agent will automatically join the call and handle the conversation.

## Deploy to LiveKit Cloud

```bash
lk agent create
```

