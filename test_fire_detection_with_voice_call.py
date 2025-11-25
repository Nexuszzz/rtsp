"""
Test Fire Detection → Voice Call Integration
==============================================
Simulate fire detection and trigger voice call alert

This script simulates fire detection and sends to proxy server
which will trigger:
  1. WhatsApp photo alert
  2. Emergency voice calls (Twilio)
  3. MQTT buzzer activation
"""
import cv2
import numpy as np
import requests
import json
import time
from datetime import datetime

print("=" * 80)
print("🔥 FIRE DETECTION → VOICE CALL TEST")
print("=" * 80)

# Configuration
PROXY_URL = "http://localhost:8080"
FIRE_DETECTION_API = f"{PROXY_URL}/api/fire-detection"

# Check proxy server
print("\n🔍 Checking proxy server...")
try:
    response = requests.get(f"{PROXY_URL}/health", timeout=5)
    if response.status_code == 200:
        print("✅ Proxy server is running!")
        health = response.json()
        print(f"   MQTT: {health.get('mqtt')}")
        print(f"   Clients: {health.get('clients')}")
    else:
        print("❌ Proxy server returned error!")
        print("   Please start proxy-server first")
        exit(1)
except Exception as e:
    print(f"❌ Cannot connect to proxy server: {e}")
    print("\n💡 Start proxy server first:")
    print("   cd d:\\IotCobwengdev-backup-20251103-203857\\proxy-server")
    print("   npm start")
    exit(1)

# Check voice call server
print("\n🔍 Checking voice call server...")
try:
    response = requests.get("http://localhost:3002/health", timeout=5)
    if response.status_code == 200:
        print("✅ Voice call server is running!")
        health = response.json()
        print(f"   Twilio: {'ENABLED' if health.get('twilioEnabled') else 'DISABLED'}")
        print(f"   MQTT: {'Connected' if health.get('mqttConnected') else 'Disconnected'}")
        print(f"   Emergency Numbers: {health.get('emergencyNumbersCount')}")
        
        if not health.get('twilioEnabled'):
            print("\n⚠️  WARNING: Twilio is DISABLED!")
            print("   Voice calls will NOT work")
            print("   Add credentials to voice-call-server\\.env")
            
        if health.get('emergencyNumbersCount', 0) == 0:
            print("\n⚠️  WARNING: No emergency numbers configured!")
            print("   Add numbers via:")
            print("   - Dashboard: http://localhost:5173")
            print("   - Or API: POST /api/voice-call/numbers")
            
    else:
        print("⚠️  Voice call server not responding")
except Exception as e:
    print(f"⚠️  Voice call server not available: {e}")

# Create fake fire image for testing
print("\n📷 Creating simulated fire detection image...")
img = np.zeros((480, 640, 3), dtype=np.uint8)

# Draw fire effect (red-orange gradient)
fire_region = img[150:350, 200:400]
for y in range(fire_region.shape[0]):
    intensity = int(255 * (1 - y / fire_region.shape[0]))
    fire_region[y, :] = [0, intensity // 2, intensity]  # BGR

# Draw bounding box
cv2.rectangle(img, (200, 150), (400, 350), (0, 0, 255), 3)

# Add labels
cv2.putText(img, 'FIRE DETECTED - TEST', (180, 130), 
            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

cv2.putText(img, f'{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}', 
            (10, img.shape[0] - 10),
            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)

cv2.putText(img, 'Confidence: 89%', (210, 175),
            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

print("✅ Test image created!")

# Show image (optional)
show_image = input("\n❓ Show test image before sending? (y/n): ").strip().lower()
if show_image == 'y':
    cv2.imshow('Simulated Fire Detection', img)
    print("   Press any key to close...")
    cv2.waitKey(0)
    cv2.destroyAllWindows()

# Prepare detection data
detection_data = {
    'confidence': 0.89,
    'bbox': [200, 150, 400, 350],  # [x1, y1, x2, y2]
    'cameraIp': '192.168.1.100',
    'cameraId': 'test_camera_lab',
    'yoloModel': 'yolov8n_test',
    'geminiScore': 0.92,
    'geminiVerified': 'true',
    'geminiReason': 'Visible orange-red fire pattern with high intensity. Clear flame characteristics detected.'
}

# Encode image
print("\n📤 Encoding image...")
ok, jpg = cv2.imencode('.jpg', img, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
if not ok:
    print("❌ Failed to encode image!")
    exit(1)

print("✅ Image encoded!")

# Confirm before sending
print("\n" + "=" * 80)
print("READY TO SEND FIRE DETECTION")
print("=" * 80)
print("\nThis will trigger:")
print("  ✅ WhatsApp photo alert (if connected)")
print("  ✅ Emergency voice calls (if configured)")
print("  ✅ MQTT alert to ESP32 DevKit")
print("  ✅ Dashboard notification")
print()
confirm = input("❓ Send fire detection now? (y/n): ").strip().lower()

if confirm != 'y':
    print("\n❌ Test cancelled by user")
    exit(0)

# Send to proxy server
print("\n" + "=" * 80)
print("SENDING FIRE DETECTION")
print("=" * 80)

try:
    files = {
        'snapshot': ('fire_test.jpg', jpg.tobytes(), 'image/jpeg')
    }
    
    print("\n📡 Sending to proxy server...")
    response = requests.post(
        FIRE_DETECTION_API,
        files=files,
        data=detection_data,
        timeout=10
    )
    
    if response.status_code == 200:
        result = response.json()
        
        if result.get('success'):
            detection = result.get('detection', {})
            
            print("\n✅ FIRE DETECTION SENT SUCCESSFULLY!")
            print("\n📋 Detection Details:")
            print(f"   ID: {detection.get('id')}")
            print(f"   Timestamp: {detection.get('timestamp')}")
            print(f"   Confidence: {detection.get('confidence')*100:.1f}%")
            print(f"   Gemini Score: {detection.get('geminiScore')*100:.1f}%")
            print(f"   Camera: {detection.get('cameraId')}")
            print(f"   Snapshot: {detection.get('snapshotUrl')}")
            
            print("\n🔄 Processing...")
            print("   → MQTT published to lab/zaks/fire_photo")
            print("   → WhatsApp server will send photo")
            print("   → Voice call server will make calls")
            print("   → ESP32 DevKit will activate buzzer")
            
            print("\n⏳ Wait 10 seconds for all alerts...")
            time.sleep(10)
            
            print("\n" + "=" * 80)
            print("VERIFICATION")
            print("=" * 80)
            
            print("\n❓ Check if alerts were received:")
            print("\n1. WhatsApp Photo Alert:")
            wa_received = input("   Did you receive WhatsApp message with photo? (y/n): ").strip().lower()
            
            print("\n2. Emergency Voice Call:")
            call_received = input("   Did you receive emergency phone call? (y/n): ").strip().lower()
            
            print("\n3. MQTT Alert:")
            mqtt_received = input("   Did ESP32 buzzer activate? (y/n/skip): ").strip().lower()
            
            # Summary
            print("\n" + "=" * 80)
            print("TEST SUMMARY")
            print("=" * 80)
            
            all_success = True
            
            print(f"\n✅ Fire detection sent: SUCCESS")
            
            if wa_received == 'y':
                print(f"✅ WhatsApp alert: SUCCESS")
            else:
                print(f"❌ WhatsApp alert: FAILED")
                all_success = False
            
            if call_received == 'y':
                print(f"✅ Voice call alert: SUCCESS")
            else:
                print(f"❌ Voice call alert: FAILED")
                all_success = False
                print(f"   💡 Check:")
                print(f"      - Is number verified? (trial account)")
                print(f"      - Voice call server logs")
                print(f"      - Twilio console: https://console.twilio.com/us1/monitor/logs/calls")
            
            if mqtt_received == 'y':
                print(f"✅ MQTT alert: SUCCESS")
            elif mqtt_received == 'skip':
                print(f"⏭️  MQTT alert: SKIPPED")
            else:
                print(f"❌ MQTT alert: FAILED")
            
            if all_success:
                print("\n🎉 ALL SYSTEMS WORKING PERFECTLY!")
            else:
                print("\n⚠️  Some alerts failed. Check configuration.")
            
            print("\n📊 View logs:")
            print("   - WhatsApp: whatsapp-server terminal")
            print("   - Voice Call: voice-call-server terminal")
            print("   - Proxy: proxy-server terminal")
            print("   - Twilio: https://console.twilio.com/us1/monitor/logs/calls")
            
        else:
            print(f"\n❌ API Error: {result.get('error')}")
    else:
        print(f"\n❌ HTTP {response.status_code}: {response.text[:200]}")
        
except requests.exceptions.Timeout:
    print("\n❌ Request timeout (>10s)")
except requests.exceptions.ConnectionError:
    print("\n❌ Connection error - is proxy server running?")
except Exception as e:
    print(f"\n❌ Error: {e}")

print("\n" + "=" * 80)
print("TEST COMPLETE")
print("=" * 80)
print()
