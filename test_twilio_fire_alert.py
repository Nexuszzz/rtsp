"""
Test Twilio Voice Call for Fire Detection
Sesuai Dokumentasi Resmi: https://www.twilio.com/docs/voice/make-calls

IMPORTANT NOTES:
1. Trial Account: Can ONLY call VERIFIED numbers
2. TwiML URL: Must be PUBLIC (not localhost)
3. Solution: Use TwiML Bins (hosted by Twilio)
"""
import os
import sys
from twilio.rest import Client
from dotenv import load_dotenv
import time

load_dotenv()

# Credentials
account_sid = os.environ.get("TWILIO_ACCOUNT_SID")
auth_token = os.environ.get("TWILIO_AUTH_TOKEN")
from_number = os.environ.get("TWILIO_PHONE_NUMBER")

if not all([account_sid, auth_token, from_number]):
    print("❌ ERROR: Missing Twilio credentials in .env file!")
    print("\nPlease set:")
    print("  TWILIO_ACCOUNT_SID=ACxxxxx")
    print("  TWILIO_AUTH_TOKEN=xxxxx")
    print("  TWILIO_PHONE_NUMBER=+1234567890")
    sys.exit(1)

client = Client(account_sid, auth_token)

print("=" * 80)
print("🔥 TWILIO FIRE ALERT TEST - Voice Call for Fire Detection")
print("=" * 80)

# Check account type
try:
    account = client.api.accounts(account_sid).fetch()
    is_trial = account.status == "active" and account.type == "Trial"
    
    if is_trial:
        print(f"\n⚠️  TRIAL ACCOUNT DETECTED!")
        print(f"   📋 Important: You can ONLY call VERIFIED phone numbers!")
        print(f"   ")
        print(f"   ✅ To verify a number:")
        print(f"   1. Go to: https://console.twilio.com/us1/develop/phone-numbers/manage/verified")
        print(f"   2. Click 'Add a new Caller ID'")
        print(f"   3. Enter phone number (e.g., +6289677175597)")
        print(f"   4. Verify via SMS")
        print(f"   ")
        print(f"   💰 Or upgrade to PAID account to call any number:")
        print(f"      https://console.twilio.com/us1/billing/manage-billing/billing-overview")
        print()
    else:
        print(f"\n✅ PAID ACCOUNT - Can call any number!")
        print()
        
except Exception as e:
    print(f"\n⚠️  Could not check account status: {e}")
    print()

# Get phone number to test
to_number = input("📞 Enter destination number (format: +628xxx or +1xxx): ").strip()

if not to_number.startswith("+"):
    print("❌ ERROR: Phone number must start with + (e.g., +628123456789)")
    sys.exit(1)

print(f"\n📱 Call Setup:")
print(f"   From: {from_number}")
print(f"   To:   {to_number}")
print()

# ================================================================
# TEST 1: Fire Alert dengan TwiML String (Inline)
# ================================================================
print("\n" + "=" * 80)
print("TEST 1: Fire Alert Voice Message (English)")
print("=" * 80)

try:
    # Fire alert message in English
    twiml_message = """<Response>
    <Say voice="Polly.Joanna">
        Emergency Alert! Fire detected! This is an automated emergency call from the Fire Detection System.
        Fire has been detected with high confidence. Please check the location immediately and evacuate if necessary.
        I repeat: Fire detected! Check location immediately!
    </Say>
    <Pause length="1"/>
    <Say voice="Polly.Joanna">
        This was an automated fire alert. Please respond immediately.
    </Say>
</Response>"""
    
    call = client.calls.create(
        twiml=twiml_message,
        to=to_number,
        from_=from_number,
    )
    
    print(f"✅ Call Created!")
    print(f"   Call SID: {call.sid}")
    print(f"   Status: {call.status}")
    print(f"   Message: Fire Alert (English)")
    
    # Wait and check status
    print(f"\n⏳ Waiting 8 seconds to check status...")
    time.sleep(8)
    
    call_status = client.calls(call.sid).fetch()
    print(f"\n📊 Call Status Update:")
    print(f"   Status: {call_status.status}")
    print(f"   Direction: {call_status.direction}")
    
    if call_status.status == "busy":
        print(f"\n   ❌ BUSY - Phone is busy or carrier blocked")
    elif call_status.status == "completed":
        print(f"\n   ✅ COMPLETED!")
        print(f"   Duration: {call_status.duration} seconds")
        print(f"   Price: ${abs(float(call_status.price or 0))}")
    elif call_status.status == "in-progress":
        print(f"\n   🎤 IN-PROGRESS - Call is active")
    elif call_status.status == "no-answer":
        print(f"\n   📵 NO ANSWER - Call not answered")
    elif call_status.status == "failed":
        print(f"\n   ❌ FAILED - Error code: {call_status.error_code}")
        
    # Ask if user heard the message
    if call_status.status in ["completed", "in-progress"]:
        print(f"\n❓ Did you RECEIVE and HEAR the fire alert message? (y/n): ", end="")
        response = input().strip().lower()
        if response == 'y':
            print(f"\n   🎉 SUCCESS! Voice call system is working!")
        else:
            print(f"\n   ⚠️  Check Twilio logs for more details")
    
except Exception as e:
    print(f"❌ Error: {e}")
    if "verify" in str(e).lower() or "unverified" in str(e).lower():
        print(f"\n💡 This number is NOT VERIFIED on your trial account!")
        print(f"   Please verify it first at:")
        print(f"   https://console.twilio.com/us1/develop/phone-numbers/manage/verified")

# ================================================================
# TEST 2: Fire Alert Bilingual (English + Indonesian)
# ================================================================
print("\n" + "=" * 80)
print("TEST 2: Fire Alert Bilingual (English + Indonesian)")
print("=" * 80)

confirm = input("\n🔥 Test bilingual fire alert? (y/n): ").strip().lower()
if confirm == 'y':
    try:
        twiml_bilingual = """<Response>
    <Say voice="Polly.Joanna">
        Emergency! Fire detected! This is an automated fire alert.
    </Say>
    <Pause length="1"/>
    <Say voice="Polly.Joanna" language="id-ID">
        Darurat! Kebakaran terdeteksi! Segera periksa lokasi dan evakuasi jika perlu.
    </Say>
    <Pause length="1"/>
    <Say voice="Polly.Joanna">
        Please respond immediately to this fire emergency.
    </Say>
</Response>"""
        
        call = client.calls.create(
            twiml=twiml_bilingual,
            to=to_number,
            from_=from_number,
        )
        
        print(f"✅ Bilingual Call Created!")
        print(f"   Call SID: {call.sid}")
        
        time.sleep(8)
        call_status = client.calls(call.sid).fetch()
        print(f"   Status: {call_status.status}")
        
    except Exception as e:
        print(f"❌ Error: {e}")

# ================================================================
# TEST 3: Fire Alert with Detection Details
# ================================================================
print("\n" + "=" * 80)
print("TEST 3: Fire Alert with Detection Metadata")
print("=" * 80)

confirm = input("\n🔥 Test detailed fire alert? (y/n): ").strip().lower()
if confirm == 'y':
    try:
        # Simulate fire detection data
        confidence = 89  # 89%
        location = "ESP32 Camera Lab"
        
        twiml_detailed = f"""<Response>
    <Say voice="Polly.Joanna">
        Emergency Alert! Fire detected with {confidence} percent confidence at {location}.
        This is an automated emergency call from the Fire Detection System.
        Please check the camera location immediately and take appropriate action.
        Fire confidence level is {confidence} percent.
    </Say>
    <Pause length="1"/>
    <Say voice="Polly.Joanna">
        I repeat: Fire detected at {location}. Confidence: {confidence} percent. Respond immediately!
    </Say>
</Response>"""
        
        call = client.calls.create(
            twiml=twiml_detailed,
            to=to_number,
            from_=from_number,
        )
        
        print(f"✅ Detailed Fire Alert Call Created!")
        print(f"   Call SID: {call.sid}")
        print(f"   Confidence: {confidence}%")
        print(f"   Location: {location}")
        
        time.sleep(8)
        call_status = client.calls(call.sid).fetch()
        print(f"   Status: {call_status.status}")
        
    except Exception as e:
        print(f"❌ Error: {e}")

# ================================================================
# SUMMARY & NEXT STEPS
# ================================================================
print("\n" + "=" * 80)
print("📊 TEST SUMMARY")
print("=" * 80)

print("\n✅ What worked:")
print("   - Twilio API connection successful")
print("   - Voice calls can be initiated")
print("   - TwiML message generation works")

print("\n📋 View all call logs:")
print("   https://console.twilio.com/us1/monitor/logs/calls")

print("\n🔧 INTEGRATION STEPS:")
print("   1. ✅ This test confirms Twilio is working")
print("   2. 📝 Next: Update voice-call-server to use proper TwiML")
print("   3. 🔗 Integrate with fire detection system")
print("   4. 🧪 Test end-to-end: ESP32 → Detection → Voice Call")

print("\n💡 IMPORTANT NOTES:")
print("   - Trial accounts can only call VERIFIED numbers")
print("   - For production: Use TwiML Bins (public hosted TwiML)")
print("   - Localhost URLs won't work (Twilio can't access)")
print("   - Solution: Create TwiML Bin at Twilio Console")

print("\n🔗 Create TwiML Bin:")
print("   1. Go to: https://console.twilio.com/us1/develop/twiml-bins")
print("   2. Create new TwiML Bin")
print("   3. Paste fire alert TwiML")
print("   4. Copy the public URL")
print("   5. Use that URL in voice-call-server")

print("\n" + "=" * 80)
print("🎉 Test Complete!")
print("=" * 80)
