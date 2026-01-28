import os
import json
import asyncio
from datetime import datetime as dt, timedelta
from typing import Dict, List, Optional
from dotenv import load_dotenv
from livekit import agents, rtc, api
from livekit.agents import AgentServer, AgentSession, Agent, room_io, function_tool, RunContext, get_job_context
from livekit.plugins import openai

load_dotenv(".env.local")

# Default greeting message
DEFAULT_GREETING = "Hello! i am ruchika?"

# Default agent instructions
DEFAULT_INSTRUCTIONS = """You are a friendly Indian assistant speaking with an Indian accent.
Use Indian English expressions like "kindly", "please do the needful", "itself", "only", "na", "ji".
Speak naturally with Indian speech patterns and intonation.
Keep responses brief and helpful."""

# Default OpenAI configuration
DEFAULT_VOICE = "echo"  # Male voice (changed from "alloy" which is neutral/unisex)
DEFAULT_MODEL = "gpt-4o-mini-realtime-preview"

# Your Twilio phone number for outbound calls
OUTBOUND_PHONE_NUMBER = "+19048713918"


class Assistant(Agent):
    def __init__(self) -> None:
        super().__init__(
            instructions="""You are a friendly Indian assistant speaking with an Indian accent. 
Use Indian English expressions like "kindly", "please do the needful", "itself", "only", "na", "ji".
Speak naturally with Indian speech patterns and intonation.
Keep responses brief and helpful."""
        )


server = AgentServer()

# Persistent appointment storage file
APPOINTMENTS_FILE = "appointments.json"

# In-memory appointment storage (loaded from file)
# Structure: {person_id: [{"id": str, "date": str (ISO format), "duration_minutes": int, "description": str}, ...]}
appointments: Dict[str, List[Dict]] = {}


def load_appointments() -> Dict[str, List[Dict]]:
    """Load appointments from JSON file."""
    if os.path.exists(APPOINTMENTS_FILE):
        try:
            with open(APPOINTMENTS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                # Convert date strings back to datetime objects
                result = {}
                for person_id, apt_list in data.items():
                    result[person_id] = []
                    for apt in apt_list:
                        apt_copy = apt.copy()
                        apt_copy["date"] = dt.fromisoformat(apt["date"])
                        result[person_id].append(apt_copy)
                return result
        except Exception as e:
            print(f"⚠️ Error loading appointments: {e}")
            return {}
    return {}


def save_appointments():
    """Save appointments to JSON file."""
    try:
        # Convert datetime objects to ISO format strings for JSON serialization
        data = {}
        for person_id, apt_list in appointments.items():
            data[person_id] = []
            for apt in apt_list:
                apt_copy = apt.copy()
                apt_copy["date"] = apt["date"].isoformat()
                data[person_id].append(apt_copy)
        
        with open(APPOINTMENTS_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"💾 Saved {sum(len(v) for v in appointments.values())} appointments to {APPOINTMENTS_FILE}")
    except Exception as e:
        print(f"⚠️ Error saving appointments: {e}")


# Load appointments on startup
appointments = load_appointments()
print(f"📅 Loaded {sum(len(v) for v in appointments.values())} appointments from {APPOINTMENTS_FILE}")


def get_person_id_from_context(context: RunContext) -> str:
    """Extract person identifier from the context (phone number or participant identity)."""
    try:
        job_ctx = get_job_context()
        if job_ctx and job_ctx.room and job_ctx.room.remote_participants:
            # Get the first remote participant's identity (usually phone number)
            participant = next(iter(job_ctx.room.remote_participants.values()))
            return participant.identity
    except Exception:
        pass
    return "unknown"


def parse_datetime(date_str: str, time_str: str) -> dt:
    """Parse date and time strings into a datetime object."""
    # Try common date formats
    date_formats = ["%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%B %d, %Y", "%b %d, %Y"]
    time_formats = ["%H:%M", "%I:%M %p", "%I:%M%p"]
    
    parsed_date = None
    parsed_time = None
    
    for fmt in date_formats:
        try:
            parsed_date = dt.strptime(date_str.strip(), fmt).date()
            break
        except ValueError:
            continue
    
    if not parsed_date:
        raise ValueError(f"Could not parse date: {date_str}")
    
    for fmt in time_formats:
        try:
            parsed_time = dt.strptime(time_str.strip(), fmt).time()
            break
        except ValueError:
            continue
    
    if not parsed_time:
        raise ValueError(f"Could not parse time: {time_str}")
    
    return dt.combine(parsed_date, parsed_time)


def check_overlap(person_id: str, start_time: dt, duration_minutes: int) -> Optional[Dict]:
    """Check if the requested time slot overlaps with existing appointments for this person."""
    if person_id not in appointments:
        return None
    
    end_time = start_time + timedelta(minutes=duration_minutes)
    
    for appointment in appointments[person_id]:
        appt_start = appointment["date"]
        appt_end = appt_start + timedelta(minutes=appointment["duration_minutes"])
        
        # Check for overlap
        if not (end_time <= appt_start or start_time >= appt_end):
            return appointment
    
    return None


@function_tool()
async def get_current_datetime(context: RunContext) -> str:
    """Get the current date and time. Use this when the user asks what day it is, what time it is, what's the date, or similar questions about the current moment."""
    now = dt.now()
    return now.strftime("%A, %B %d, %Y. The time is %I:%M %p.")


@function_tool()
async def schedule_appointment(
    context: RunContext,
    date: str,
    time: str,
    duration_minutes: int = 30,
    description: str = "Appointment"
) -> str:
    """Schedule an appointment for the caller. 
    
    Args:
        date: Date in format YYYY-MM-DD, MM/DD/YYYY, or "January 27, 2026"
        time: Time in format HH:MM (24-hour) or "3:45 PM" (12-hour)
        duration_minutes: Duration of appointment in minutes (default: 30)
        description: Description or purpose of the appointment
    
    Returns:
        Confirmation message with appointment details or error if time slot is unavailable.
    """
    person_id = get_person_id_from_context(context)
    
    try:
        # Parse the date and time
        appointment_time = parse_datetime(date, time)
        
        # Check if appointment is in the past
        if appointment_time < dt.now():
            return f"Sorry, cannot schedule appointments in the past. The requested time {appointment_time.strftime('%B %d, %Y at %I:%M %p')} has already passed."
        
        # Check for overlaps
        overlap = check_overlap(person_id, appointment_time, duration_minutes)
        if overlap:
            overlap_end = overlap["date"] + timedelta(minutes=overlap["duration_minutes"])
            return f"Sorry, this time slot is already booked. You have an existing appointment on {overlap['date'].strftime('%B %d, %Y at %I:%M %p')} until {overlap_end.strftime('%I:%M %p')} for '{overlap['description']}'. Please choose a different time."
        
        # Create appointment
        appointment_id = f"apt_{person_id}_{appointment_time.strftime('%Y%m%d_%H%M')}"
        appointment = {
            "id": appointment_id,
            "date": appointment_time,
            "duration_minutes": duration_minutes,
            "description": description
        }
        
        # Store appointment
        if person_id not in appointments:
            appointments[person_id] = []
        appointments[person_id].append(appointment)
        
        # Sort appointments by date
        appointments[person_id].sort(key=lambda x: x["date"])
        
        # Save to file
        save_appointments()
        
        end_time = appointment_time + timedelta(minutes=duration_minutes)
        return f"Appointment scheduled successfully! Your appointment is on {appointment_time.strftime('%A, %B %d, %Y at %I:%M %p')} until {end_time.strftime('%I:%M %p')} for '{description}'. Appointment ID: {appointment_id}"
    
    except ValueError as e:
        return f"Sorry, I couldn't understand the date or time format. Please provide the date in format like '2026-01-27' or 'January 27, 2026' and time like '3:45 PM' or '15:45'. Error: {str(e)}"
    except Exception as e:
        return f"Sorry, there was an error scheduling your appointment: {str(e)}"


@function_tool()
async def get_my_appointments(context: RunContext) -> str:
    """Get all scheduled appointments for the caller. Returns a list of upcoming appointments."""
    person_id = get_person_id_from_context(context)
    
    if person_id not in appointments or not appointments[person_id]:
        return "You have no scheduled appointments."
    
    # Filter out past appointments
    now = dt.now()
    upcoming = [apt for apt in appointments[person_id] if apt["date"] >= now]
    
    if not upcoming:
        return "You have no upcoming appointments."
    
    # Sort by date
    upcoming.sort(key=lambda x: x["date"])
    
    result = "Your upcoming appointments:\n"
    for i, apt in enumerate(upcoming, 1):
        end_time = apt["date"] + timedelta(minutes=apt["duration_minutes"])
        result += f"{i}. {apt['date'].strftime('%A, %B %d, %Y at %I:%M %p')} until {end_time.strftime('%I:%M %p')} - {apt['description']}\n"
    
    return result.strip()


@function_tool()
async def check_available_slots(
    context: RunContext,
    date: str,
    duration_minutes: int = 30
) -> str:
    """Check available time slots for a specific date. 
    
    Args:
        date: Date in format YYYY-MM-DD, MM/DD/YYYY, or "January 27, 2026"
        duration_minutes: Duration needed in minutes (default: 30)
    
    Returns:
        List of available time slots for that date.
    """
    person_id = get_person_id_from_context(context)
    
    try:
        # Parse the date
        date_formats = ["%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%B %d, %Y", "%b %d, %Y"]
        parsed_date = None
        
        for fmt in date_formats:
            try:
                parsed_date = dt.strptime(date.strip(), fmt).date()
                break
            except ValueError:
                continue
        
        if not parsed_date:
            return f"Could not parse date: {date}. Please use format like '2026-01-27' or 'January 27, 2026'"
        
        # Get existing appointments for this person on this date
        existing_appointments = []
        if person_id in appointments:
            for apt in appointments[person_id]:
                if apt["date"].date() == parsed_date:
                    existing_appointments.append(apt)
        
        # Generate available slots (9 AM to 5 PM, every 30 minutes)
        start_hour = 9
        end_hour = 17
        slot_interval = 30
        
        available_slots = []
        current_time = dt.combine(parsed_date, dt.min.time().replace(hour=start_hour))
        end_of_day = dt.combine(parsed_date, dt.min.time().replace(hour=end_hour))
        
        now = dt.now()
        
        while current_time + timedelta(minutes=duration_minutes) <= end_of_day:
            # Skip if slot is in the past
            if current_time < now:
                current_time += timedelta(minutes=slot_interval)
                continue
            
            slot_end = current_time + timedelta(minutes=duration_minutes)
            
            # Check if this slot overlaps with any existing appointment
            has_overlap = False
            for apt in existing_appointments:
                apt_end = apt["date"] + timedelta(minutes=apt["duration_minutes"])
                if not (slot_end <= apt["date"] or current_time >= apt_end):
                    has_overlap = True
                    break
            
            if not has_overlap:
                available_slots.append(current_time)
            
            current_time += timedelta(minutes=slot_interval)
        
        if not available_slots:
            return f"No available slots found for {parsed_date.strftime('%B %d, %Y')} with duration of {duration_minutes} minutes. All slots are booked or in the past."
        
        result = f"Available slots for {parsed_date.strftime('%A, %B %d, %Y')} ({duration_minutes} minutes):\n"
        for slot in available_slots[:10]:  # Show first 10 slots
            result += f"- {slot.strftime('%I:%M %p')}\n"
        
        if len(available_slots) > 10:
            result += f"... and {len(available_slots) - 10} more slots available."
        
        return result.strip()
    
    except Exception as e:
        return f"Error checking available slots: {str(e)}"


@function_tool()
async def cancel_appointment(
    context: RunContext,
    date: str,
    time: str
) -> str:
    """Cancel an existing appointment.
    
    Args:
        date: Date of appointment in format YYYY-MM-DD, MM/DD/YYYY, or "January 27, 2026"
        time: Time of appointment in format HH:MM or "3:45 PM"
    
    Returns:
        Confirmation message or error if appointment not found.
    """
    person_id = get_person_id_from_context(context)
    
    if person_id not in appointments or not appointments[person_id]:
        return "You have no appointments to cancel."
    
    try:
        appointment_time = parse_datetime(date, time)
        
        # Find and remove the appointment
        found = False
        for i, apt in enumerate(appointments[person_id]):
            # Check if date and time match (within 5 minutes tolerance)
            time_diff = abs((apt["date"] - appointment_time).total_seconds())
            if time_diff < 300:  # 5 minutes tolerance
                removed = appointments[person_id].pop(i)
                # Save to file
                save_appointments()
                return f"Appointment cancelled successfully. Your appointment on {removed['date'].strftime('%B %d, %Y at %I:%M %p')} for '{removed['description']}' has been cancelled."
        
        return f"No appointment found for {appointment_time.strftime('%B %d, %Y at %I:%M %p')}. Please check your appointments and try again."
    
    except ValueError as e:
        return f"Could not parse date or time: {str(e)}. Please provide date like '2026-01-27' and time like '3:45 PM'."
    except Exception as e:
        return f"Error cancelling appointment: {str(e)}"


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
    # Get greeting, instructions, and OpenAI config from room metadata - fetch explicitly from API
    greeting = DEFAULT_GREETING
    instructions = DEFAULT_INSTRUCTIONS
    voice = DEFAULT_VOICE
    model = DEFAULT_MODEL
    openai_api_key = None
    
    print(f"🔍 DEBUG: Room name: {ctx.room.name}")
    print(f"🔍 DEBUG: ctx.room.metadata (initial): {ctx.room.metadata}")
    
    # Try to get metadata from ctx.room first
    room_metadata = ctx.room.metadata
    
    # Always fetch from API to get latest metadata
    try:
        lk_api = api.LiveKitAPI()
        # Use list_rooms to find the room by name
        rooms_response = await lk_api.room.list_rooms(
            api.ListRoomsRequest(names=[ctx.room.name])
        )
        if rooms_response and rooms_response.rooms:
            room_info = rooms_response.rooms[0]
            print(f"🔍 DEBUG: Room info from API - metadata: {room_info.metadata}")
            if room_info.metadata:
                room_metadata = room_info.metadata
        await lk_api.aclose()
    except Exception as e:
        print(f"⚠️ Failed to fetch room metadata from API: {e}")
        import traceback
        traceback.print_exc()
    
    # Parse metadata
    print(f"🔍 DEBUG: Final room_metadata: {room_metadata}")
    if room_metadata:
        try:
            metadata = json.loads(room_metadata)
            print(f"🔍 DEBUG: Parsed metadata: {metadata}")
            greeting = metadata.get("greeting", DEFAULT_GREETING)
            instructions = metadata.get("instructions", DEFAULT_INSTRUCTIONS)
            voice = metadata.get("voice", DEFAULT_VOICE)
            model = metadata.get("model", DEFAULT_MODEL)
            openai_api_key = metadata.get("openai_api_key")
            
            print(f"📢 ✅ Using custom greeting from metadata: '{greeting}'")
            if instructions != DEFAULT_INSTRUCTIONS:
                print(f"📢 ✅ Using custom instructions from metadata")
            else:
                print(f"📢 Using default instructions")
            if voice != DEFAULT_VOICE:
                print(f"📢 ✅ Using custom voice from metadata: '{voice}'")
            else:
                print(f"📢 Using default voice: '{voice}'")
            
            # Validate voice is a string and not empty
            if not isinstance(voice, str) or not voice.strip():
                print(f"⚠️ WARNING: Invalid voice value '{voice}', using default '{DEFAULT_VOICE}'")
                voice = DEFAULT_VOICE
            
            # Normalize voice to lowercase for consistency
            voice = voice.strip().lower()
            
            # List of ACTUALLY valid Realtime API voices (as per OpenAI API)
            valid_voices = [
                "alloy", "ash", "ballad", "coral", "echo", "sage", "shimmer", "verse", 
                "marin", "cedar"
            ]
            
            # Voice mapping for invalid voices (e.g., onyx/nova/fable -> valid male voices)
            voice_mapping = {
                "onyx": "echo",      # onyx -> echo (male voice)
                "nova": "shimmer",   # nova -> shimmer (female voice)
                "fable": "ballad",   # fable -> ballad (male voice)
            }
            
            # Check if voice needs mapping
            if voice in voice_mapping:
                mapped_voice = voice_mapping[voice]
                print(f"⚠️ WARNING: Voice '{voice}' is not supported by Realtime API")
                print(f"   Mapping '{voice}' -> '{mapped_voice}' (valid male voice)")
                voice = mapped_voice
            elif voice not in valid_voices:
                print(f"⚠️ WARNING: Voice '{voice}' is not valid for Realtime API")
                print(f"   Valid voices: {', '.join(valid_voices)}")
                print(f"   Falling back to default voice '{DEFAULT_VOICE}'")
                voice = DEFAULT_VOICE
            else:
                print(f"✅ Voice '{voice}' is valid for Realtime API")
            if model != DEFAULT_MODEL:
                print(f"📢 ✅ Using custom model from metadata: '{model}'")
            else:
                print(f"📢 Using default model: '{model}'")
            if openai_api_key:
                print(f"📢 ✅ Using custom OpenAI API key from metadata")
                # Set the API key in environment for this session
                os.environ["OPENAI_API_KEY"] = openai_api_key
            else:
                print(f"📢 Using OpenAI API key from environment")
        except json.JSONDecodeError as e:
            print(f"⚠️ Failed to parse room metadata: {e}")
            print(f"   Raw metadata: {room_metadata}")
            print(f"📢 Using default values")
    else:
        print(f"📢 ⚠️ No metadata found, using default values")
    
    print(f"🔍 DEBUG: Final greeting value that will be used: '{greeting}'")
    print(f"🔍 DEBUG: Final instructions length: {len(instructions)} characters")
    print(f"🔍 DEBUG: Final voice: '{voice}', model: '{model}'")

    # Create agent with greeting embedded in instructions and tools
    class GreetingAssistant(Agent):
        def __init__(self, greeting_msg: str, agent_instructions: str) -> None:
            # Combine custom instructions with greeting requirement and tool usage
            full_instructions = f"""{agent_instructions}

IMPORTANT: When the conversation starts and you detect someone has joined, you MUST say exactly this greeting first: "{greeting_msg}"
After saying this exact greeting, continue helping the user naturally.

You have access to the following tools:
1. get_current_datetime - Use when user asks about current date/time
2. schedule_appointment - Use when user wants to book an appointment. Always check for overlaps first.
3. get_my_appointments - Use when user asks to see their appointments or "what appointments do I have"
4. check_available_slots - Use when user asks what times are available or wants to see available slots
5. cancel_appointment - Use when user wants to cancel an appointment

For appointment scheduling:
- Each person has their own separate appointment calendar (no overlap between different people's appointments)
- When scheduling, always check for overlaps with the person's existing appointments
- If a time slot conflicts, suggest alternative available times
- Be helpful and confirm appointment details clearly"""
            super().__init__(
                instructions=full_instructions,
                tools=[
                    get_current_datetime,
                    schedule_appointment,
                    get_my_appointments,
                    check_available_slots,
                    cancel_appointment,
                ],
            )

    # Low latency realtime model config with TTS for greeting
    # Use dynamic voice and model from metadata
    print(f"🔍 VOICE DEBUG: Creating RealtimeModel with voice='{voice}', model='{model}'")
    print(f"🔍 VOICE DEBUG: Creating TTS with voice='{voice}'")
    
    realtime_model = openai.realtime.RealtimeModel(
        model=model,
        voice=voice,
        temperature=0.5,
        turn_detection={
            "type": "server_vad",
            "threshold": 0.5,
            "prefix_padding_ms": 200,
            "silence_duration_ms": 200,
        },
    )
    
    # Verify the voice is set correctly in RealtimeModel's default options
    if hasattr(realtime_model, '_default_opts') and hasattr(realtime_model._default_opts, 'voice'):
        actual_voice = realtime_model._default_opts.voice
        print(f"🔍 VOICE DEBUG: RealtimeModel._default_opts.voice = '{actual_voice}'")
        if actual_voice != voice:
            print(f"⚠️ WARNING: Voice mismatch! Expected '{voice}', but RealtimeModel has '{actual_voice}'")
    else:
        print(f"⚠️ VOICE DEBUG: Could not verify RealtimeModel voice setting")
    
    tts_model = openai.TTS(voice=voice)
    
    print(f"🔍 VOICE DEBUG: TTS model created with voice: {tts_model.voice if hasattr(tts_model, 'voice') else 'N/A'}")
    
    session = AgentSession(
        llm=realtime_model,
        tts=tts_model,
    )

    # Start session normally
    print(f"🎤 Agent will greet with: {greeting}")
    print(f"🔍 VOICE DEBUG: Session created with voice='{voice}' for both LLM and TTS")
    await session.start(
        room=ctx.room,
        agent=GreetingAssistant(greeting, instructions),
    )
    
    # CRITICAL: Explicitly update the Realtime session voice IMMEDIATELY after start
    # This ensures the voice is set before any responses are generated
    try:
        # Access the RealtimeModel's sessions directly - they should exist immediately after start
        if hasattr(realtime_model, 'sessions') and realtime_model.sessions:
            rt_session = realtime_model.sessions[0]
            
            # Check current voice setting before update
            if hasattr(rt_session, '_opts') and hasattr(rt_session._opts, 'voice'):
                current_voice = rt_session._opts.voice
                print(f"🔍 VOICE DEBUG: Current session voice BEFORE update: '{current_voice}'")
                if current_voice != voice:
                    print(f"⚠️ VOICE MISMATCH: Session has '{current_voice}' but should be '{voice}'")
            
            if hasattr(rt_session, 'session_update'):
                print(f"🔍 VOICE DEBUG: IMMEDIATELY updating RealtimeSession voice to '{voice}'")
                rt_session.session_update(voice=voice)
                
                # Verify the update worked
                if hasattr(rt_session, '_opts') and hasattr(rt_session._opts, 'voice'):
                    updated_voice = rt_session._opts.voice
                    print(f"🔍 VOICE DEBUG: Session voice AFTER update: '{updated_voice}'")
                    if updated_voice == voice:
                        print(f"🔍 VOICE DEBUG: ✅ Voice successfully updated to '{voice}'")
                    else:
                        print(f"⚠️ VOICE DEBUG: ❌ Voice update failed! Still '{updated_voice}' instead of '{voice}'")
                else:
                    print(f"🔍 VOICE DEBUG: ✅ Voice update call completed")
            else:
                print(f"⚠️ VOICE DEBUG: RealtimeSession found but no session_update method")
        else:
            print(f"⚠️ VOICE DEBUG: No active sessions found - trying again after brief delay...")
            # Brief delay and retry
            await asyncio.sleep(0.2)
            if hasattr(realtime_model, 'sessions') and realtime_model.sessions:
                rt_session = realtime_model.sessions[0]
                if hasattr(rt_session, 'session_update'):
                    print(f"🔍 VOICE DEBUG: Updating RealtimeSession voice to '{voice}' (retry)")
                    rt_session.session_update(voice=voice)
                    print(f"🔍 VOICE DEBUG: ✅ Voice update completed")
                else:
                    print(f"⚠️ VOICE DEBUG: Still no session_update method available")
            else:
                print(f"⚠️ VOICE DEBUG: Still no sessions found - voice may default to '{DEFAULT_VOICE}'")
    except Exception as e:
        print(f"⚠️ VOICE DEBUG: Failed to update session voice explicitly: {e}")
        import traceback
        traceback.print_exc()
        print(f"⚠️ WARNING: Voice may default to '{DEFAULT_VOICE}' instead of '{voice}'")
    
    # Wait for participant to connect
    if not ctx.room.remote_participants:
        print("⏳ Waiting for participant to connect...")
        participant_connected = asyncio.Event()
        
        def on_participant_connected(participant):
            print(f"✅ Participant connected: {participant.identity}")
            participant_connected.set()
        
        ctx.room.on("participant_connected", on_participant_connected)
        await participant_connected.wait()
    else:
        print("✅ Participant already connected")
    
    # Wait for audio to be ready
    await asyncio.sleep(1.0)
    
    # CRITICAL: Re-fetch greeting, instructions, and OpenAI config one more time to ensure we have the latest values
    try:
        lk_api_final = api.LiveKitAPI()
        rooms_response_final = await lk_api_final.room.list_rooms(
            api.ListRoomsRequest(names=[ctx.room.name])
        )
        if rooms_response_final and rooms_response_final.rooms:
            room_info_final = rooms_response_final.rooms[0]
            if room_info_final and room_info_final.metadata:
                try:
                    metadata_final = json.loads(room_info_final.metadata)
                    greeting_final = metadata_final.get("greeting", greeting)
                    instructions_final = metadata_final.get("instructions", instructions)
                    voice_final = metadata_final.get("voice", voice)
                    model_final = metadata_final.get("model", model)
                    openai_api_key_final = metadata_final.get("openai_api_key")
                    
                    if greeting_final != greeting:
                        print(f"⚠️ WARNING: Greeting changed! Old: '{greeting}', New: '{greeting_final}'")
                        greeting = greeting_final
                    if instructions_final != instructions:
                        print(f"⚠️ WARNING: Instructions changed!")
                        instructions = instructions_final
                    if voice_final != voice:
                        print(f"⚠️ WARNING: Voice changed! Old: '{voice}', New: '{voice_final}'")
                        voice = voice_final
                    if model_final != model:
                        print(f"⚠️ WARNING: Model changed! Old: '{model}', New: '{model_final}'")
                        model = model_final
                    if openai_api_key_final and openai_api_key_final != openai_api_key:
                        print(f"⚠️ WARNING: OpenAI API key changed!")
                        openai_api_key = openai_api_key_final
                        os.environ["OPENAI_API_KEY"] = openai_api_key
                    
                    print(f"🔍 FINAL VERIFICATION: Greeting='{greeting}', Voice='{voice}', Model='{model}'")
                except:
                    pass
        await lk_api_final.aclose()
    except Exception as e:
        print(f"⚠️ Failed final metadata fetch: {e}")
    
    # Final check - ensure we're using the right greeting
    print(f"🔍 FINAL CHECK: About to speak greeting = '{greeting}'")
    print(f"🔍 FINAL CHECK: DEFAULT_GREETING = '{DEFAULT_GREETING}'")
    print(f"🔍 FINAL CHECK: Are they equal? {greeting == DEFAULT_GREETING}")
    print(f"🔍 FINAL CHECK: Greeting length = {len(greeting)}, Default length = {len(DEFAULT_GREETING)}")
    
    # Store greeting in a local variable to prevent any closure issues
    greeting_to_speak = greeting
    print(f"🔍 FINAL CHECK: greeting_to_speak = '{greeting_to_speak}'")
    
    # Speak greeting using TTS
    print(f"🎤 Speaking greeting via TTS: '{greeting_to_speak}'")
    try:
        await session.say(greeting_to_speak, allow_interruptions=False)
        print(f"✅ Greeting spoken successfully: '{greeting_to_speak}'")
    except Exception as e:
        print(f"❌ Failed to speak greeting: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    agents.cli.run_app(server)

