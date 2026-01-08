import os
from dotenv import load_dotenv
from livekit import agents, rtc, api
from livekit.agents import AgentServer, AgentSession, Agent, room_io
from livekit.plugins import (
    openai,
    noise_cancellation,
)

load_dotenv(".env.local")

# Your Twilio phone number for outbound calls
OUTBOUND_PHONE_NUMBER = "+19048713918"


class Assistant(Agent):
    def __init__(self) -> None:
        super().__init__(
            instructions="""You are a helpful voice AI assistant making an outbound phone call.
            Be professional, friendly, and concise in your responses.
            You are calling on behalf of your organization to assist the person you're calling."""
        )


server = AgentServer()


async def make_outbound_call(destination_number: str) -> str:
    """
    Make an outbound call to the specified phone number.
    Returns the room name where the call will take place.
    """
    lk_api = api.LiveKitAPI()
    
    # Create a unique room for this call
    room_name = f"outbound-call-{destination_number.replace('+', '')}"
    
    # Create SIP participant (make the outbound call)
    sip_call = await lk_api.sip.create_sip_participant(
        api.CreateSIPParticipantRequest(
            sip_trunk_id="",  # Leave empty to use default outbound trunk
            sip_call_to=destination_number,
            room_name=room_name,
            participant_identity=f"caller-{destination_number}",
            participant_name="Phone Call",
            play_dialtone=True,
        )
    )
    
    await lk_api.aclose()
    return room_name


@server.rtc_session()
async def my_agent(ctx: agents.JobContext):
    session = AgentSession(
        llm=openai.realtime.RealtimeModel(
            model="gpt-4o-mini-realtime-preview",
            voice="coral"
        )
    )

    # Check if this is a SIP call (telephony)
    is_telephony = any(
        p.kind == rtc.ParticipantKind.PARTICIPANT_KIND_SIP 
        for p in ctx.room.remote_participants.values()
    )

    await session.start(
        room=ctx.room,
        agent=Assistant(),
        room_options=room_io.RoomOptions(
            audio_input=room_io.AudioInputOptions(
                # Use telephony-optimized noise cancellation for phone calls
                noise_cancellation=noise_cancellation.BVCTelephony() if is_telephony else noise_cancellation.BVC(),
            ),
        ),
    )

    if is_telephony:
        await session.generate_reply(
            instructions="Greet the person you called. Introduce yourself as an AI assistant and explain why you're calling."
        )
    else:
        await session.generate_reply(
            instructions="Greet the user and offer your assistance."
        )


if __name__ == "__main__":
    agents.cli.run_app(server)

