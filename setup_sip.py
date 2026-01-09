"""
Setup SIP trunk for self-hosted LiveKit server.

Usage:
    uv run setup_sip.py
"""

import asyncio
import os
from dotenv import load_dotenv
from livekit import api

load_dotenv(".env.local")

# Configuration - Update these values
TWILIO_SIP_ADDRESS = "livekitoutboundsts.pstn.twilio.com"
TWILIO_PHONE_NUMBER = "+19048713918"
TWILIO_SIP_USERNAME = "livekituser"
TWILIO_SIP_PASSWORD = "SecurePass123!"  # Update with your actual password


async def create_outbound_trunk():
    """Create an outbound SIP trunk for Twilio."""
    
    lk_api = api.LiveKitAPI()
    
    try:
        # List existing trunks first
        print("📋 Listing existing SIP trunks...")
        trunks = await lk_api.sip.list_sip_outbound_trunk(
            api.ListSIPOutboundTrunkRequest()
        )
        
        for trunk in trunks.items:
            print(f"   Found: {trunk.name} (ID: {trunk.sip_trunk_id})")
        
        # Create new outbound trunk
        print("\n📞 Creating outbound SIP trunk...")
        
        trunk_info = api.SIPOutboundTrunkInfo(
            name="Twilio Outbound",
            address=TWILIO_SIP_ADDRESS,
            numbers=[TWILIO_PHONE_NUMBER],
            auth_username=TWILIO_SIP_USERNAME,
            auth_password=TWILIO_SIP_PASSWORD,
        )
        
        result = await lk_api.sip.create_sip_outbound_trunk(
            api.CreateSIPOutboundTrunkRequest(trunk=trunk_info)
        )
        
        print(f"\n✅ Outbound trunk created!")
        print(f"   Trunk ID: {result.sip_trunk_id}")
        print(f"   Name: {result.name}")
        print(f"   Address: {result.address}")
        print(f"   Numbers: {result.numbers}")
        
        print(f"\n📝 Add this to your .env.local:")
        print(f"   SIP_TRUNK_ID={result.sip_trunk_id}")
        
        return result.sip_trunk_id
        
    except Exception as e:
        print(f"❌ Error: {e}")
        raise
    finally:
        await lk_api.aclose()


async def create_inbound_trunk(ec2_public_ip: str):
    """Create an inbound SIP trunk to receive calls."""
    
    lk_api = api.LiveKitAPI()
    
    try:
        print("\n📞 Creating inbound SIP trunk...")
        
        trunk_info = api.SIPInboundTrunkInfo(
            name="Twilio Inbound",
            numbers=[TWILIO_PHONE_NUMBER],
            # Allowed addresses (Twilio's SIP IPs)
            allowed_addresses=[
                "54.172.60.0/30",
                "54.244.51.0/30", 
                "54.171.127.192/30",
                "35.156.191.128/30",
                "54.65.63.192/30",
                "54.169.127.128/30",
                "54.252.254.64/30",
                "177.71.206.192/30",
            ],
        )
        
        result = await lk_api.sip.create_sip_inbound_trunk(
            api.CreateSIPInboundTrunkRequest(trunk=trunk_info)
        )
        
        print(f"\n✅ Inbound trunk created!")
        print(f"   Trunk ID: {result.sip_trunk_id}")
        
        return result.sip_trunk_id
        
    except Exception as e:
        print(f"❌ Error: {e}")
        raise
    finally:
        await lk_api.aclose()


async def create_dispatch_rule():
    """Create a dispatch rule to route incoming calls to rooms."""
    
    lk_api = api.LiveKitAPI()
    
    try:
        print("\n📋 Creating dispatch rule...")
        
        rule = api.SIPDispatchRule(
            dispatch_rule_individual=api.SIPDispatchRuleIndividual(
                room_prefix="call-"
            )
        )
        
        result = await lk_api.sip.create_sip_dispatch_rule(
            api.CreateSIPDispatchRuleRequest(rule=rule)
        )
        
        print(f"✅ Dispatch rule created!")
        print(f"   Rule ID: {result.sip_dispatch_rule_id}")
        
        return result.sip_dispatch_rule_id
        
    except Exception as e:
        print(f"❌ Error: {e}")
        raise
    finally:
        await lk_api.aclose()


async def list_all_sip_config():
    """List all SIP configuration."""
    
    lk_api = api.LiveKitAPI()
    
    try:
        print("\n📋 Current SIP Configuration:")
        print("=" * 50)
        
        # List outbound trunks
        print("\n🔹 Outbound Trunks:")
        outbound = await lk_api.sip.list_sip_outbound_trunk(
            api.ListSIPOutboundTrunkRequest()
        )
        if outbound.items:
            for trunk in outbound.items:
                print(f"   - {trunk.name} (ID: {trunk.sip_trunk_id})")
                print(f"     Address: {trunk.address}")
                print(f"     Numbers: {trunk.numbers}")
        else:
            print("   No outbound trunks found")
        
        # List inbound trunks
        print("\n🔹 Inbound Trunks:")
        inbound = await lk_api.sip.list_sip_inbound_trunk(
            api.ListSIPInboundTrunkRequest()
        )
        if inbound.items:
            for trunk in inbound.items:
                print(f"   - {trunk.name} (ID: {trunk.sip_trunk_id})")
                print(f"     Numbers: {trunk.numbers}")
        else:
            print("   No inbound trunks found")
        
        # List dispatch rules
        print("\n🔹 Dispatch Rules:")
        rules = await lk_api.sip.list_sip_dispatch_rule(
            api.ListSIPDispatchRuleRequest()
        )
        if rules.items:
            for rule in rules.items:
                print(f"   - ID: {rule.sip_dispatch_rule_id}")
        else:
            print("   No dispatch rules found")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        raise
    finally:
        await lk_api.aclose()


async def main():
    import sys
    
    if len(sys.argv) < 2:
        print("Usage:")
        print("  uv run setup_sip.py list              - List all SIP config")
        print("  uv run setup_sip.py create-outbound   - Create outbound trunk")
        print("  uv run setup_sip.py create-inbound    - Create inbound trunk")
        print("  uv run setup_sip.py create-dispatch   - Create dispatch rule")
        print("  uv run setup_sip.py setup-all         - Setup everything")
        return
    
    command = sys.argv[1]
    
    if command == "list":
        await list_all_sip_config()
    elif command == "create-outbound":
        await create_outbound_trunk()
    elif command == "create-inbound":
        if len(sys.argv) < 3:
            print("Please provide your EC2 public IP:")
            print("  uv run setup_sip.py create-inbound YOUR_EC2_IP")
            return
        await create_inbound_trunk(sys.argv[2])
    elif command == "create-dispatch":
        await create_dispatch_rule()
    elif command == "setup-all":
        trunk_id = await create_outbound_trunk()
        await create_dispatch_rule()
        print(f"\n🎉 Setup complete! Update your .env.local with:")
        print(f"   SIP_TRUNK_ID={trunk_id}")
    else:
        print(f"Unknown command: {command}")


if __name__ == "__main__":
    asyncio.run(main())

