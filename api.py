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
import json
import traceback
import logging
from datetime import datetime
from typing import Optional
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn
from livekit import api

# Setup logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

load_dotenv(".env.local")

# Configuration
SIP_TRUNK_ID = os.getenv("SIP_TRUNK_ID")
API_PORT = int(os.getenv("API_PORT", "8000"))

# OpenAI Realtime API Pricing (per minute of audio)
# Prices are approximate and may vary - check https://openai.com/pricing for latest
OPENAI_PRICING = {
    "gpt-4o-mini-realtime-preview": {
        "input_per_minute": 0.15,  # USD per minute of input audio
        "output_per_minute": 0.15,  # USD per minute of output audio
        "total_per_minute": 0.30,  # Total per minute (input + output)
        "currency": "USD",
        "description": "Lower cost model, suitable for most use cases"
    },
    "gpt-4o-realtime-preview": {
        "input_per_minute": 0.60,  # USD per minute of input audio
        "output_per_minute": 0.60,  # USD per minute of output audio
        "total_per_minute": 1.20,  # Total per minute (input + output)
        "currency": "USD",
        "description": "Higher quality model with better capabilities"
    }
}

# USD to INR conversion rate (approximate, update as needed)
USD_TO_INR_RATE = 83.0  # Update this rate periodically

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
    greeting: Optional[str] = "Hello! How can I help you today?"
    instructions: Optional[str] = None  # Agent instructions - if not provided, uses default
    openai_api_key: Optional[str] = None  # OpenAI API key - if not provided, uses env variable
    voice: Optional[str] = "echo"  # Voice for TTS and Realtime model (male voice)
    model: Optional[str] = "gpt-4o-mini-realtime-preview"  # OpenAI Realtime model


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
            "DELETE /call/{room_name}": "End a call",
            "GET /pricing": "Get OpenAI Realtime API pricing",
            "GET /calculate-cost": "Calculate estimated cost for a call"
        },
        "note": "Pricing information is approximate. Check https://openai.com/pricing for latest rates."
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
        # Create the room with greeting, instructions, and OpenAI config in metadata
        print(f"🔍 API DEBUG: Received greeting from request: '{request.greeting}'")
        print(f"🔍 API DEBUG: Received instructions from request: '{request.instructions}'")
        print(f"🔍 API DEBUG: Received voice from request: '{request.voice}'")
        print(f"🔍 API DEBUG: Received model from request: '{request.model}'")
        print(f"🔍 API DEBUG: Received openai_api_key: {'***' if request.openai_api_key else 'None'}")
        
        metadata_dict = {"greeting": request.greeting}
        if request.instructions:
            metadata_dict["instructions"] = request.instructions
        if request.voice:
            metadata_dict["voice"] = request.voice
        if request.model:
            metadata_dict["model"] = request.model
        if request.openai_api_key:
            metadata_dict["openai_api_key"] = request.openai_api_key
        
        room_metadata = json.dumps(metadata_dict)
        print(f"🔍 API DEBUG: Room metadata JSON: {room_metadata}")
        print(f"🔍 API DEBUG: Room name: {room_name}")
        
        await lk_api.room.create_room(
            api.CreateRoomRequest(name=room_name, metadata=room_metadata)
        )
        print(f"✅ API DEBUG: Room created with metadata")
        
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
            "greeting": request.greeting,
            "instructions": request.instructions,
            "voice": request.voice,
            "model": request.model,
            "openai_api_key_set": bool(request.openai_api_key),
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
        error_msg = f"Error making call: {str(e)}"
        logger.error(error_msg)
        logger.error(traceback.format_exc())
        print(f"❌ {error_msg}")
        print(traceback.format_exc())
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


class UpdateGreetingRequest(BaseModel):
    greeting: str


@app.put("/call/{room_name}/greeting")
async def update_greeting(room_name: str, request: UpdateGreetingRequest):
    """Update the greeting for an active call's room."""
    
    lk_api = api.LiveKitAPI()
    
    try:
        room_metadata = json.dumps({"greeting": request.greeting})
        
        await lk_api.room.update_room_metadata(
            api.UpdateRoomMetadataRequest(room=room_name, metadata=room_metadata)
        )
        
        # Update local record
        if room_name in active_calls:
            active_calls[room_name]["greeting"] = request.greeting
        
        return {"success": True, "message": f"Greeting updated", "greeting": request.greeting}
        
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


@app.get("/pricing")
async def get_pricing(currency: Optional[str] = "USD"):
    """Get OpenAI Realtime API pricing information."""
    
    pricing_result = {}
    for model, prices in OPENAI_PRICING.items():
        pricing_result[model] = prices.copy()
        if currency.upper() == "INR":
            pricing_result[model]["input_per_minute_inr"] = round(prices["input_per_minute"] * USD_TO_INR_RATE, 2)
            pricing_result[model]["output_per_minute_inr"] = round(prices["output_per_minute"] * USD_TO_INR_RATE, 2)
            pricing_result[model]["total_per_minute_inr"] = round(prices["total_per_minute"] * USD_TO_INR_RATE, 2)
            pricing_result[model]["currency_display"] = "INR"
        else:
            pricing_result[model]["currency_display"] = "USD"
    
    result = {
        "pricing": pricing_result,
        "currency": currency.upper(),
        "usd_to_inr_rate": USD_TO_INR_RATE if currency.upper() == "INR" else None,
        "note": "Prices are per minute of audio processed (input + output). Prices are approximate and may vary.",
        "source": "Check https://openai.com/pricing for latest official pricing",
        "last_updated": "2026-01-27"
    }
    
    return result


class CostCalculationRequest(BaseModel):
    model: str = "gpt-4o-mini-realtime-preview"
    duration_minutes: float
    include_input: bool = True
    include_output: bool = True
    currency: Optional[str] = "USD"  # USD or INR


@app.post("/calculate-cost")
async def calculate_cost(request: CostCalculationRequest):
    """Calculate estimated cost for a call based on duration and model."""
    
    if request.model not in OPENAI_PRICING:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown model: {request.model}. Available models: {list(OPENAI_PRICING.keys())}"
        )
    
    pricing = OPENAI_PRICING[request.model]
    
    # Calculate cost components
    input_cost = 0.0
    output_cost = 0.0
    
    if request.include_input:
        input_cost = pricing["input_per_minute"] * request.duration_minutes
    
    if request.include_output:
        output_cost = pricing["output_per_minute"] * request.duration_minutes
    
    total_cost = input_cost + output_cost
    
    # Calculate cost per second for reference
    cost_per_second = total_cost / (request.duration_minutes * 60) if request.duration_minutes > 0 else 0
    
    # Convert to requested currency
    if request.currency.upper() == "INR":
        input_cost_display = round(input_cost * USD_TO_INR_RATE, 2)
        output_cost_display = round(output_cost * USD_TO_INR_RATE, 2)
        total_cost_display = round(total_cost * USD_TO_INR_RATE, 2)
        cost_per_minute_display = round(pricing["total_per_minute"] * USD_TO_INR_RATE, 2)
        cost_per_second_display = round(cost_per_second * USD_TO_INR_RATE, 6)
        currency_display = "INR"
    else:
        input_cost_display = round(input_cost, 4)
        output_cost_display = round(output_cost, 4)
        total_cost_display = round(total_cost, 4)
        cost_per_minute_display = round(pricing["total_per_minute"], 2)
        cost_per_second_display = round(cost_per_second, 6)
        currency_display = "USD"
    
    result = {
        "model": request.model,
        "duration_minutes": request.duration_minutes,
        "duration_seconds": request.duration_minutes * 60,
        "cost_breakdown": {
            f"input_cost_{currency_display.lower()}": input_cost_display,
            f"output_cost_{currency_display.lower()}": output_cost_display,
            f"total_cost_{currency_display.lower()}": total_cost_display
        },
        f"cost_per_minute_{currency_display.lower()}": cost_per_minute_display,
        f"cost_per_second_{currency_display.lower()}": cost_per_second_display,
        "currency": currency_display,
        "note": "This is an estimate. Actual costs may vary based on actual audio processing time."
    }
    
    # Always include USD values for reference
    if request.currency.upper() == "INR":
        result["usd_reference"] = {
            "input_cost_usd": round(input_cost, 4),
            "output_cost_usd": round(output_cost, 4),
            "total_cost_usd": round(total_cost, 4),
            "cost_per_minute_usd": round(pricing["total_per_minute"], 2),
            "exchange_rate": USD_TO_INR_RATE
        }
    
    return result


if __name__ == "__main__":
    print("🚀 Starting LiveKit Outbound Call API...")
    print(f"📞 SIP Trunk ID: {SIP_TRUNK_ID or 'NOT CONFIGURED'}")
    print(f"🌐 API running at: http://localhost:{API_PORT}")
    print(f"📖 API docs at: http://localhost:{API_PORT}/docs")
    uvicorn.run(app, host="0.0.0.0", port=API_PORT)

