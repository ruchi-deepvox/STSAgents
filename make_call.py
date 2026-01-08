"""
Script to make outbound calls using the LiveKit SIP integration.

Usage:
    uv run make_call.py +1234567890

Environment variables:
    SIP_TRUNK_ID - Your LiveKit outbound SIP trunk ID (required)
"""

import asyncio
import sys
import os
from dotenv import load_dotenv
from livekit import api

load_dotenv(".env.local")

# Get the SIP trunk ID from environment variable
SIP_TRUNK_ID = os.getenv("SIP_TRUNK_ID")


async def make_outbound_call(destination_number: str):
    """Make an outbound call to the specified phone number."""
    
    if not SIP_TRUNK_ID:
        print("❌ Error: SIP_TRUNK_ID environment variable is not set!")
        print("\n📋 To get your SIP trunk ID:")
        print("   1. Go to https://cloud.livekit.io/projects/p_/telephony/config")
        print("   2. Find your outbound trunk and copy the ID (starts with 'ST_')")
        print("   3. Add it to your .env.local file: SIP_TRUNK_ID=ST_xxxxx")
        return
    
    print(f"📞 Initiating call to {destination_number}...")
    print(f"   Using trunk: {SIP_TRUNK_ID}")
    
    lk_api = api.LiveKitAPI()
    
    # Create a unique room for this call
    room_name = f"outbound-call-{destination_number.replace('+', '').replace(' ', '')}"
    
    try:
        # Create the room first
        await lk_api.room.create_room(
            api.CreateRoomRequest(name=room_name)
        )
        print(f"✅ Room created: {room_name}")
        
        # Make the outbound call
        sip_participant = await lk_api.sip.create_sip_participant(
            api.CreateSIPParticipantRequest(
                sip_trunk_id=SIP_TRUNK_ID,
                sip_call_to=destination_number,
                room_name=room_name,
                participant_identity=f"phone-{destination_number.replace('+', '')}",
                participant_name="Phone Call",
                play_dialtone=True,
            )
        )
        
        print(f"✅ Call initiated!")
        print(f"   Participant ID: {sip_participant.participant_id}")
        print(f"   Room: {room_name}")
        print(f"\n🤖 The agent will automatically join and handle the conversation.")
        
    except Exception as e:
        print(f"❌ Error making call: {e}")
        raise
    finally:
        await lk_api.aclose()


def main():
    if len(sys.argv) < 2:
        print("Usage: uv run make_call.py <phone_number>")
        print("Example: uv run make_call.py +14155551234")
        sys.exit(1)
    
    destination = sys.argv[1]
    
    # Ensure phone number starts with +
    if not destination.startswith("+"):
        destination = f"+{destination}"
    
    asyncio.run(make_outbound_call(destination))


if __name__ == "__main__":
    main()

