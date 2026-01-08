"""
FastAPI server for making outbound calls via LiveKit SIP integration.

Usage:
    uv run api.py

Endpoints:
    POST /call - Make an outbound call
    GET /calls - List active calls
    DELETE /call/{room_name} - End a call
"""

import os
import uuid
from datetime import datetime
from typing import Optional
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn
from livekit import api

load_dotenv(".env.local")

# Configuration
SIP_TRUNK_ID = os.getenv("SIP_TRUNK_ID")
API_PORT = int(os.getenv("API_PORT", "8000"))

app = FastAPI(
    title="LiveKit Outbound Call API",
    description="API for making outbound calls using LiveKit SIP integration",
    version="1.0.0"
)

# Enable CORS for frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Store active calls in memory (use a database for production)
active_calls: dict = {}


class CallRequest(BaseModel):
    phone_number: str
    participant_name: Optional[str] = "Phone Call"


class CallResponse(BaseModel):
    success: bool
    room_name: str
    participant_id: str
    phone_number: str
    message: str


class CallInfo(BaseModel):
    room_name: str
    phone_number: str
    participant_id: str
    participant_name: str
    started_at: str
    status: str


@app.get("/")
async def root():
    return {
        "service": "LiveKit Outbound Call API",
        "version": "1.0.0",
        "endpoints": {
            "POST /call": "Make an outbound call",
            "GET /calls": "List active calls",
            "DELETE /call/{room_name}": "End a call"
        }
    }


@app.post("/call", response_model=CallResponse)
async def make_call(request: CallRequest):
    """Make an outbound call to the specified phone number."""
    
    if not SIP_TRUNK_ID:
        raise HTTPException(
            status_code=500,
            detail="SIP_TRUNK_ID environment variable is not set. Please configure it in .env.local"
        )
    
    phone_number = request.phone_number.strip()
    
    # Ensure phone number starts with +
    if not phone_number.startswith("+"):
        phone_number = f"+{phone_number}"
    
    # Create a unique room for this call
    call_id = str(uuid.uuid4())[:8]
    room_name = f"call-{phone_number.replace('+', '')}-{call_id}"
    
    lk_api = api.LiveKitAPI()
    
    try:
        # Create the room first
        await lk_api.room.create_room(
            api.CreateRoomRequest(name=room_name)
        )
        
        # Make the outbound call
        sip_participant = await lk_api.sip.create_sip_participant(
            api.CreateSIPParticipantRequest(
                sip_trunk_id=SIP_TRUNK_ID,
                sip_call_to=phone_number,
                room_name=room_name,
                participant_identity=f"phone-{phone_number.replace('+', '')}",
                participant_name=request.participant_name,
                play_dialtone=True,
            )
        )
        
        # Store call info
        active_calls[room_name] = {
            "room_name": room_name,
            "phone_number": phone_number,
            "participant_id": sip_participant.participant_id,
            "participant_name": request.participant_name,
            "started_at": datetime.now().isoformat(),
            "status": "active"
        }
        
        return CallResponse(
            success=True,
            room_name=room_name,
            participant_id=sip_participant.participant_id,
            phone_number=phone_number,
            message=f"Call initiated to {phone_number}"
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        await lk_api.aclose()


@app.get("/calls")
async def list_calls():
    """List all active calls."""
    return {
        "active_calls": list(active_calls.values()),
        "total": len(active_calls)
    }


@app.get("/call/{room_name}")
async def get_call(room_name: str):
    """Get information about a specific call."""
    if room_name not in active_calls:
        raise HTTPException(status_code=404, detail="Call not found")
    return active_calls[room_name]


@app.delete("/call/{room_name}")
async def end_call(room_name: str):
    """End a call by deleting the room."""
    
    lk_api = api.LiveKitAPI()
    
    try:
        # Delete the room (this will end the call)
        await lk_api.room.delete_room(
            api.DeleteRoomRequest(room=room_name)
        )
        
        # Remove from active calls
        if room_name in active_calls:
            call_info = active_calls.pop(room_name)
            call_info["status"] = "ended"
            return {"success": True, "message": f"Call ended", "call": call_info}
        
        return {"success": True, "message": f"Room {room_name} deleted"}
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        await lk_api.aclose()


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "sip_trunk_configured": bool(SIP_TRUNK_ID)
    }


if __name__ == "__main__":
    print("🚀 Starting LiveKit Outbound Call API...")
    print(f"📞 SIP Trunk ID: {SIP_TRUNK_ID or 'NOT CONFIGURED'}")
    print(f"🌐 API running at: http://localhost:{API_PORT}")
    print(f"📖 API docs at: http://localhost:{API_PORT}/docs")
    uvicorn.run(app, host="0.0.0.0", port=API_PORT)

