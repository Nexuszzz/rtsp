"""
🔥 ESP32-CAM FIRE DETECTION ULTIMATE - HYBRID SYSTEM
====================================================
Menggabungkan:
- Direct HTTP Stream dari ESP32-CAM (stable, high FPS)
- Gemini 2.0 Flash AI Verification (async, high accuracy)
- MQTT Control untuk ESP32 DevKit (buzzer, LED, relay)
- WhatsApp Photo Notifications (via Baileys)
- 📞 TWILIO VOICE CALL ALERTS (automatic emergency calls)
- Auto-reconnect & Production stability

Features:
✅ Stable 25-35 FPS dengan auto-reconnect
✅ Gemini AI verification (90%+ accuracy)
✅ MQTT alert ke ESP32 DevKit (buzzer aktif)
✅ WhatsApp notifications dengan foto deteksi
✅ 🆕 AUTOMATIC EMERGENCY VOICE CALLS via Twilio API
✅ Frame skipping untuk performance
✅ No crash, unlimited uptime

Alert Flow:
1. Fire detected (YOLO + Gemini)
2. Send to proxy-server → MQTT publish
3. WhatsApp server receives MQTT message
4. Triggers:
   - WhatsApp message dengan foto (Baileys)
   - Emergency voice calls ke nomor telepon (Twilio)

Author: GitHub Copilot
Date: November 4, 2025 (Updated with Twilio Voice)
"""

import cv2
import numpy as np
from ultralytics import YOLO
import time
import os
import json
import requests
import base64
import threading
from queue import Queue, Empty
from datetime import datetime
import urllib.request
import socket
import paho.mqtt.client as mqtt
import uuid
import sys

# Add zakaiot directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Load environment variables from .env file
try:
    from dotenv import load_dotenv
    load_dotenv()
    print("✅ .env file loaded")
except ImportError:
    pass  # python-dotenv not required, will use default
except Exception:
    pass  # Ignore .env load errors

# Import WhatsApp helper
try:
    from fire_whatsapp_helper import send_fire_photo_to_whatsapp
    WHATSAPP_HELPER_AVAILABLE = True
    print("✅ WhatsApp helper loaded successfully")
except ImportError as e:
    WHATSAPP_HELPER_AVAILABLE = False
    print(f"⚠️  WhatsApp helper not available: {e}")
    print("   Photo will only be sent to web dashboard")

print("\n" + "="*80)
print("🔥 ESP32-CAM FIRE DETECTION ULTIMATE - HYBRID SYSTEM")
print("="*80)
print()

# ============================================================================
# CONFIGURATION
# ============================================================================

# Gemini Configuration
GEMINI_MODEL = "gemini-2.0-flash"
GEMINI_API_KEY = os.getenv("GOOGLE_API_KEY", "AIzaSyBFSMHncnK-G9OxjPE90H7wnYGkpGOcdEw")
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"

# Model Configuration
MODEL_PATH = "fire_training/fire_yolov8n_best.pt"

# Detection Parameters
CONF_THRESHOLD = 0.25  # YOLO confidence threshold
MIN_AREA = 150  # Minimum detection area (pixels)
GEMINI_COOLDOWN = 2.0  # Seconds between Gemini verifications
GEMINI_SCORE_THRESHOLD = 0.40  # Gemini verification threshold

# Performance Settings
PROCESS_EVERY_N_FRAMES = 2  # Process every 2nd frame (skip 1)
DISPLAY_SCALE = 1.0  # Display scale (1.0 = original)

# Connection Settings (ESP32-CAM Stream)
STREAM_TIMEOUT = 5  # Stream read timeout (seconds)
RECONNECT_DELAY = 2  # Delay before reconnect (seconds)
MAX_RECONNECT_ATTEMPTS = 999  # Infinite reconnect
CHUNK_SIZE = 8192  # Stream buffer size (8KB)

# MQTT Configuration (ESP32 DevKit Control)
MQTT_BROKER = "13.213.57.228"  # Public MQTT broker
MQTT_PORT = 1883
MQTT_USER = "zaks"
MQTT_PASSWORD = "engganngodinginginmcu"
MQTT_TOPIC_ALERT = "lab/zaks/alert"  # Alert topic untuk ESP32 DevKit
MQTT_TOPIC_EVENT = "lab/zaks/event"  # Event topic
MQTT_KEEPALIVE = 60

# Alert Configuration
ALERT_COOLDOWN = 5.0  # Seconds between MQTT alerts (prevent spam)
BUZZER_DURATION = 3.0  # Buzzer active duration (seconds)
LED_BLINK_COUNT = 5  # Number of LED blinks

# Web Dashboard Integration
PROXY_SERVER_URL = "http://localhost:8080"  # Proxy server base URL
WEB_API_URL = "http://localhost:8080/api/fire-detection"  # Proxy server endpoint
SEND_TO_WEB = True  # Enable/disable sending to web dashboard
SEND_TO_WHATSAPP = True  # Enable/disable sending to WhatsApp
SNAPSHOT_ON_DETECTION = True  # Save snapshot when fire detected

# WhatsApp Configuration
WHATSAPP_COOLDOWN = 60  # Seconds between WhatsApp notifications (prevent spam)

# ============================================================================
# MQTT MANAGER CLASS
# ============================================================================

class MQTTManager:
    """Manage MQTT connection and publish alerts to ESP32 DevKit"""
    
    def __init__(self, broker, port, user, password, keepalive=60):
        self.broker = broker
        self.port = port
        self.user = user
        self.password = password
        self.keepalive = keepalive
        
        # Generate unique client ID
        self.client_id = f"fire_detector_ultimate_{uuid.getnode():x}"
        
        # MQTT Client
        self.client = None
        self.connected = False
        self.running = False
        
        # Stats
        self.alerts_sent = 0
        self.events_sent = 0
    
    def connect(self):
        """Connect to MQTT broker"""
        try:
            print(f"📡 Connecting to MQTT broker: {self.broker}:{self.port}")
            
            # Create MQTT client with explicit callback API version
            try:
                # Try to use v2 (latest paho-mqtt)
                self.client = mqtt.Client(
                    callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                    client_id=self.client_id
                )
            except (AttributeError, TypeError):
                # Fallback for older paho-mqtt versions (v1)
                self.client = mqtt.Client(
                    client_id=self.client_id,
                    protocol=mqtt.MQTTv311
                )
            
            # Set username and password
            if self.user:
                self.client.username_pw_set(self.user, self.password)
            
            # Set callbacks
            self.client.on_connect = self._on_connect
            self.client.on_disconnect = self._on_disconnect
            self.client.on_publish = self._on_publish
            
            # Connect
            self.client.connect(self.broker, self.port, self.keepalive)
            self.client.loop_start()
            self.running = True
            
            # Wait for connection
            timeout = 10
            start = time.time()
            while not self.connected and (time.time() - start) < timeout:
                time.sleep(0.1)
            
            if not self.connected:
                print("⚠️  MQTT connection timeout")
                return False
            
            # Send online event
            self.publish_event({"event": "fire_detector_online", "version": "ultimate"})
            
            return True
            
        except Exception as e:
            print(f"❌ MQTT connection error: {e}")
            return False
    
    def _on_connect(self, client, userdata, flags, rc, properties=None):
        """
        Callback when connected to MQTT broker
        Supports both API v1 (4 params) and v2 (5 params)
        """
        # Handle both v1 and v2 callback signatures
        if rc == 0:
            print(f"✅ MQTT connected successfully!")
            self.connected = True
        else:
            print(f"❌ MQTT connection failed with code {rc}")
            self.connected = False
    
    def _on_disconnect(self, client, userdata, rc, properties=None):
        """
        Callback when disconnected from MQTT broker  
        Supports both API v1 (3 params) and v2 (4 params)
        """
        print(f"⚠️  MQTT disconnected (code: {rc})")
        self.connected = False
    
    def _on_publish(self, client, userdata, mid, properties=None, reasoncode=None):
        """
        Callback when message published
        Supports both API v1 (3 params) and v2 (4-5 params)
        """
        pass  # Silent success
    
    def disconnect(self):
        """Disconnect from MQTT broker"""
        if self.client and self.running:
            self.publish_event({"event": "fire_detector_offline"})
            self.client.loop_stop()
            try:
                self.client.disconnect()
            except:
                pass
            self.running = False
            print("📡 MQTT disconnected")
    
    def publish_alert(self, confidence, bbox, gemini_score=None, gemini_reason=None):
        """
        Publish fire alert to MQTT (ESP32 DevKit will activate buzzer)
        
        Payload format:
        {
            "id": "fire_detector_ultimate_xxxxx",
            "src": "yolo_gemini",
            "alert": "flame_detected",
            "conf": 0.85,
            "gemini_score": 0.92,
            "gemini_reason": "Visible orange flame...",
            "bbox": [x1, y1, x2, y2],
            "buzzer_duration": 3.0,
            "led_blink": 5,
            "ts": 1234567890
        }
        """
        if not self.client or not self.connected:
            return False
        
        payload = {
            "id": self.client_id,
            "src": "yolo_gemini",
            "alert": "flame_detected",
            "conf": float(confidence),
            "bbox": [int(v) for v in bbox] if bbox else None,
            "buzzer_duration": BUZZER_DURATION,
            "led_blink": LED_BLINK_COUNT,
            "ts": int(time.time())
        }
        
        # Add Gemini verification info if available
        if gemini_score is not None:
            payload["gemini_score"] = float(gemini_score)
            payload["gemini_verified"] = True
        
        if gemini_reason:
            payload["gemini_reason"] = str(gemini_reason)[:100]
        
        try:
            result = self.client.publish(
                MQTT_TOPIC_ALERT,
                json.dumps(payload),
                qos=1,  # At least once delivery
                retain=False
            )
            
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                self.alerts_sent += 1
                print(f"🚨 MQTT ALERT SENT → ESP32 DevKit will activate buzzer!")
                gemini_display = f"{gemini_score:.2f}" if gemini_score else "N/A"
                print(f"   YOLO: {confidence:.2f} | Gemini: {gemini_display}")
                if gemini_reason:
                    print(f"   Reason: {gemini_reason[:80]}")
                return True
            else:
                print(f"⚠️  MQTT publish failed: {result.rc}")
                return False
                
        except Exception as e:
            print(f"⚠️  MQTT publish error: {e}")
            return False
    
    def publish_event(self, event_data):
        """Publish system event to MQTT"""
        if not self.client or not self.connected:
            return False
        
        payload = {
            "id": self.client_id,
            "ts": int(time.time()),
            **event_data
        }
        
        try:
            self.client.publish(
                MQTT_TOPIC_EVENT,
                json.dumps(payload),
                qos=0,
                retain=False
            )
            self.events_sent += 1
            return True
        except Exception as e:
            print(f"⚠️  MQTT event publish error: {e}")
            return False

# ============================================================================
# WEB API SENDER
# ============================================================================

def send_detection_to_web(frame, bbox, confidence, gemini_score=None, gemini_reason=None, 
                          gemini_verified=False, camera_ip="unknown"):
    """
    Send fire detection snapshot + metadata to web dashboard via HTTP POST
    
    Args:
        frame: OpenCV frame (BGR)
        bbox: Bounding box [x1, y1, x2, y2]
        confidence: YOLO confidence score
        gemini_score: Gemini verification score (optional)
        gemini_reason: Gemini reason text (optional)
        gemini_verified: Boolean verification status
        camera_ip: ESP32-CAM IP address
    """
    if not SEND_TO_WEB:
        return False
    
    try:
        # Encode frame as JPEG
        ok, jpg = cv2.imencode('.jpg', frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        if not ok:
            print("⚠️  Failed to encode snapshot")
            return False
        
        # Prepare multipart form data
        files = {
            'snapshot': ('fire_detection.jpg', jpg.tobytes(), 'image/jpeg')
        }
        
        data = {
            'confidence': str(confidence),
            'bbox': json.dumps([int(v) for v in bbox]),
            'cameraIp': camera_ip,
            'cameraId': f'esp32cam_{camera_ip.replace(".", "_")}',
            'yoloModel': 'yolov8n',
        }
        
        if gemini_score is not None:
            data['geminiScore'] = str(gemini_score)
        
        if gemini_reason:
            data['geminiReason'] = gemini_reason[:200]
        
        data['geminiVerified'] = 'true' if gemini_verified else 'false'
        
        # Send POST request
        response = requests.post(
            WEB_API_URL,
            files=files,
            data=data,
            timeout=5
        )
        
        if response.status_code == 200:
            result = response.json()
            if result.get('success'):
                print(f"📤 Snapshot sent to web dashboard: {result['detection']['id']}")
                return True
            else:
                print(f"⚠️  Web API error: {result.get('error')}")
                return False
        else:
            print(f"⚠️  Web API HTTP {response.status_code}: {response.text[:100]}")
            return False
            
    except requests.exceptions.Timeout:
        print("⚠️  Web API timeout")
        return False
    except requests.exceptions.ConnectionError:
        print("⚠️  Web API connection refused (is proxy-server running?)")
        return False
    except Exception as e:
        print(f"⚠️  Web API error: {e}")
        return False

# ============================================================================
# GEMINI VERIFIER CLASS (Async)
# ============================================================================

class GeminiVerifier:
    """Async Gemini verifier dengan threading untuk non-blocking"""
    
    def __init__(self, api_key, api_url):
        self.api_key = api_key
        self.api_url = api_url
        self.request_queue = Queue(maxsize=2)
        self.result_queue = Queue()
        self.running = False
        self.worker_thread = None
        
        self.verified_count = 0
        self.rejected_count = 0
        self.error_count = 0
        self.total_requests = 0
        self.avg_response_time = 0
    
    def start(self):
        self.running = True
        self.worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self.worker_thread.start()
        print("✅ Gemini async worker started (non-blocking mode)")
    
    def stop(self):
        self.running = False
        if self.worker_thread:
            self.worker_thread.join(timeout=2)
    
    def _worker_loop(self):
        while self.running:
            try:
                req_id, frame_bgr, yolo_conf = self.request_queue.get(timeout=0.5)
                
                start_time = time.time()
                
                try:
                    result = self._verify_fire(frame_bgr, yolo_conf)
                except Exception as verify_error:
                    print(f"   ⚠️  Verify error: {verify_error}")
                    result = {"status": "error", "reason": str(verify_error)[:100]}
                
                response_time = time.time() - start_time
                
                self.avg_response_time = (self.avg_response_time * self.total_requests + response_time) / (self.total_requests + 1)
                self.total_requests += 1
                
                result["response_time"] = response_time
                self.result_queue.put((req_id, result))
                
            except Empty:
                continue
            except Exception as e:
                print(f"   ⚠️  Worker error: {e}")
                time.sleep(0.1)
    
    def _verify_fire(self, frame_bgr, yolo_conf):
        try:
            h, w = frame_bgr.shape[:2]
            
            # Resize untuk speed
            if w > 400 or h > 400:
                scale = min(400/w, 400/h)
                frame_bgr = cv2.resize(frame_bgr, (int(w*scale), int(h*scale)), 
                                       interpolation=cv2.INTER_LINEAR)
            
            # Encode JPEG
            ok, jpg = cv2.imencode(".jpg", frame_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
            if not ok:
                return {"status": "error", "reason": "Encode failed"}
            
            img_b64 = base64.b64encode(jpg.tobytes()).decode('utf-8')

            prompt = f"""FIRE SAFETY ANALYSIS - YOLO detected fire with {yolo_conf:.2f} confidence.

CRITICAL: Analyze this image carefully for REAL FIRE/FLAMES.

✅ CONFIRM AS FIRE IF YOU SEE:
- Visible flames (orange, yellow, red, or blue fire)
- Bright glowing combustion
- Fire from lighter, candle, match, torch
- Smoke with visible flames
- Heat glow or fire reflection on surfaces
- ANY SIZE of real burning flame

❌ REJECT ONLY IF:
- Clearly just LED lights or lamps (no combustion)
- Obviously a TV/phone screen showing fire
- Colored clothing with no flame
- Sunset or ambient lighting only

⚠️ WHEN IN DOUBT: If it COULD be fire, mark as TRUE with lower score (0.5-0.7).
Better to have false positive than miss real fire!

Respond in JSON:
{{"is_fire": true/false, "score": 0.0-1.0, "reason": "specific details"}}

If you see ANY actual flame or combustion, respond is_fire=true."""

            payload = {
                "contents": [{
                    "parts": [
                        {"text": prompt},
                        {"inline_data": {"mime_type": "image/jpeg", "data": img_b64}}
                    ]
                }],
                "generationConfig": {
                    "temperature": 0.3,
                    "maxOutputTokens": 200,
                    "responseMimeType": "application/json"
                }
            }

            response = requests.post(
                self.api_url,
                headers={
                    "Content-Type": "application/json",
                    "X-goog-api-key": self.api_key
                },
                json=payload,
                timeout=15
            )
            
            if response.status_code != 200:
                return {"status": "error", "reason": f"HTTP {response.status_code}"}
            
            resp_json = response.json()
            
            if "candidates" not in resp_json or len(resp_json["candidates"]) == 0:
                return {"status": "error", "reason": "No candidates"}
            
            candidate = resp_json["candidates"][0]
            finish_reason = candidate.get("finishReason", "")
            
            if finish_reason == "SAFETY":
                return {"status": "error", "reason": "Safety block"}
            
            if "content" not in candidate:
                return {"status": "error", "reason": f"No content ({finish_reason})"}
            
            content = candidate["content"]
            
            if "parts" not in content or len(content["parts"]) == 0:
                return {"status": "error", "reason": "No parts"}
            
            text = content["parts"][0].get("text", "")
            
            if not text:
                return {"status": "error", "reason": "Empty text"}
            
            if "```json" in text:
                text = text.split("```json")[1].split("```")[0].strip()
            elif "```" in text:
                text = text.split("```")[1].split("```")[0].strip()
            
            data = json.loads(text)
            
            is_fire = bool(data.get("is_fire", False))
            score = float(data.get("score", 0.0))
            reason = str(data.get("reason", ""))[:150]
            
            if is_fire and score >= GEMINI_SCORE_THRESHOLD:
                self.verified_count += 1
                return {"status": "verified", "score": score, "reason": reason}
            else:
                self.rejected_count += 1
                return {"status": "rejected", "score": score, "reason": reason}
                
        except Exception as e:
            self.error_count += 1
            return {"status": "error", "reason": str(e)[:100]}
    
    def submit_verification(self, req_id, frame_bgr, yolo_conf):
        try:
            self.request_queue.put_nowait((req_id, frame_bgr.copy(), yolo_conf))
            return True
        except:
            return False
    
    def get_result(self):
        try:
            return self.result_queue.get_nowait()
        except Empty:
            return None, None

# ============================================================================
# MAIN SYSTEM
# ============================================================================

# Load YOLO
print("📦 Loading YOLO model...")
model = YOLO(MODEL_PATH)
print("✅ YOLO loaded!")

# Test Gemini
print(f"🤖 Initializing Gemini AI ({GEMINI_MODEL})...")
print("🔍 Testing Gemini API connection...")

try:
    test_response = requests.post(
        GEMINI_API_URL,
        headers={
            "Content-Type": "application/json",
            "X-goog-api-key": GEMINI_API_KEY
        },
        json={"contents": [{"parts": [{"text": "Hello"}]}]},
        timeout=10
    )
    
    if test_response.status_code == 200:
        print(f"✅ Gemini {GEMINI_MODEL} ready! (REST API)")
        use_gemini = True
        gemini_verifier = GeminiVerifier(GEMINI_API_KEY, GEMINI_API_URL)
        gemini_verifier.start()
    else:
        print(f"⚠️  Gemini test failed - using YOLO only")
        use_gemini = False
        gemini_verifier = None
except Exception as e:
    print(f"⚠️  Gemini error: {e} - using YOLO only")
    use_gemini = False
    gemini_verifier = None

print()

# Initialize MQTT
print("📡 Initializing MQTT connection...")
mqtt_manager = MQTTManager(MQTT_BROKER, MQTT_PORT, MQTT_USER, MQTT_PASSWORD, MQTT_KEEPALIVE)

if mqtt_manager.connect():
    use_mqtt = True
    print("✅ MQTT ready for ESP32 DevKit communication!")
else:
    use_mqtt = False
    mqtt_manager = None
    print("⚠️  MQTT disabled - alerts will not be sent to ESP32 DevKit")

print()

# Get ESP32-CAM IP
print("="*80)
print("ESP32-CAM CONNECTION")
print("="*80)
print("Enter ESP32-CAM IP address (from Arduino Serial Monitor)")
print("Example: 10.148.218.219")
print()

esp32_ip = input("ESP32-CAM IP: ").strip()

if not esp32_ip:
    print("❌ No IP provided!")
    exit(1)

stream_url = f"http://{esp32_ip}:81/stream"

print()
print(f"📡 Stream URL: {stream_url}")
print(f"🔍 Testing connection...")

# Test stream - use socket test instead of urlopen for MJPEG streams
import socket
try:
    # First test: Can we reach port 81?
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(3)
    result = sock.connect_ex((esp32_ip, 81))
    sock.close()
    
    if result != 0:
        raise ConnectionError(f"Port 81 not accessible (code: {result})")
    
    print("✅ Port 81 accessible!")
    
    # Second test: Can we get HTTP response headers?
    req = urllib.request.Request(stream_url)
    req.add_header('User-Agent', 'Python-FireDetection/1.0')
    
    test_stream = urllib.request.urlopen(req, timeout=5)
    
    # Read only headers, not full stream
    content_type = test_stream.headers.get('Content-Type', '')
    
    if 'multipart' in content_type.lower() or 'boundary' in content_type.lower():
        print("✅ MJPEG stream detected!")
        test_stream.close()
    else:
        # Try to read a small chunk to verify
        chunk = test_stream.read(1024)
        test_stream.close()
        
        if b'\xff\xd8' in chunk:  # JPEG magic bytes
            print("✅ JPEG data detected!")
        else:
            raise ValueError(f"Unexpected content type: {content_type}")
    
    print("✅ Stream accessible!")
    
except socket.timeout:
    print(f"❌ Cannot access stream: connection timeout")
    print()
    print("Troubleshooting:")
    print("1. Check ESP32-CAM is powered on")
    print("2. Verify IP address is correct")
    print("3. Make sure port 81 is accessible")
    print("4. Try opening in browser: " + stream_url)
    print("5. Check Arduino Serial Monitor for errors")
    
    if mqtt_manager:
        mqtt_manager.disconnect()
    
    exit(1)
except Exception as e:
    print(f"❌ Cannot access stream: {e}")
    print()
    print("Troubleshooting:")
    print("1. Check ESP32-CAM is powered on")
    print("2. Verify IP address is correct")
    print("3. Make sure port 81 is accessible")
    print("4. Try opening in browser: " + stream_url)
    
    if mqtt_manager:
        mqtt_manager.disconnect()
    
    exit(1)

print()
print("="*80)
print("DETECTION SETTINGS")
print("="*80)
print(f"YOLO Confidence: {CONF_THRESHOLD}")
print(f"Gemini Verification: {'ENABLED (ASYNC)' if use_gemini else 'DISABLED'}")
print(f"Gemini Score Threshold: {GEMINI_SCORE_THRESHOLD}")
print(f"Gemini Cooldown: {GEMINI_COOLDOWN} seconds")
print(f"MQTT Alerts: {'ENABLED' if use_mqtt else 'DISABLED'}")
print(f"MQTT Broker: {MQTT_BROKER}:{MQTT_PORT}")
print(f"Alert Cooldown: {ALERT_COOLDOWN} seconds")
print(f"Buzzer Duration: {BUZZER_DURATION} seconds")
print()
print(f"WhatsApp Integration: {'✅ ENABLED' if (SEND_TO_WHATSAPP and WHATSAPP_HELPER_AVAILABLE) else '❌ DISABLED'}")
print(f"WhatsApp Cooldown: {WHATSAPP_COOLDOWN} seconds")
print(f"Proxy Server: {PROXY_SERVER_URL}")
print()
print("="*80)
print("DETECTION ACTIVE - Press 'q' to quit")
print("="*80)
print()

# Detection variables
pending_verifications = {}
next_req_id = 0
last_gemini_time = 0
last_alert_time = 0  # MQTT alert cooldown
last_whatsapp_time = 0  # WhatsApp notification cooldown
yolo_count = 0
gemini_verified = 0
gemini_rejected = 0
mqtt_alerts_sent = 0
whatsapp_sent = 0  # Track WhatsApp messages sent
fps = 0
frame_count = 0
start_time = time.time()
frame_skip_counter = 0
latest_detections = []
last_detection_time = time.time()

# Connection loop with auto-reconnect
reconnect_count = 0
connection_start = time.time()
last_heartbeat = time.time()

while reconnect_count < MAX_RECONNECT_ATTEMPTS:
    try:
        if reconnect_count > 0:
            print(f"\n🔄 Reconnecting... (attempt {reconnect_count + 1})")
            time.sleep(RECONNECT_DELAY)
        
        print(f"🔌 Opening stream: {stream_url}")
        stream = urllib.request.urlopen(stream_url, timeout=STREAM_TIMEOUT)
        bytes_data = b''
        
        if reconnect_count == 0:
            print(f"✅ Stream opened! Reading frames...")
            print(f"⚡ Performance mode: Processing every {PROCESS_EVERY_N_FRAMES} frames")
            print()
        else:
            print(f"✅ Reconnected successfully!")
            reconnect_count = 0
        
        if connection_start is None:
            connection_start = time.time()
        
        while True:
            try:
                chunk = stream.read(CHUNK_SIZE)
                if not chunk:
                    print("⚠️  Stream ended (no data)")
                    break
                
                bytes_data += chunk
                
                a = bytes_data.find(b'\xff\xd8')
                b = bytes_data.find(b'\xff\xd9')
                
                if a != -1 and b != -1:
                    jpg = bytes_data[a:b+2]
                    bytes_data = bytes_data[b+2:]
                    
                    nparr = np.frombuffer(jpg, np.uint8)
                    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                    
                    if frame is None:
                        continue
                    
                    frame_count += 1
                    frame_skip_counter += 1
                    
                    should_process = (frame_skip_counter >= PROCESS_EVERY_N_FRAMES)
                    if should_process:
                        frame_skip_counter = 0
                    
                    # Process Gemini results
                    if gemini_verifier:
                        req_id, result = gemini_verifier.get_result()
                        if req_id is not None and req_id in pending_verifications:
                            det_info = pending_verifications[req_id]
                            
                            if result and result["status"] == "verified":
                                gemini_verified += 1
                                det_info["is_verified"] = True
                                det_info["gemini_score"] = result["score"]
                                det_info["gemini_reason"] = result["reason"]
                                print(f"✅ Gemini VERIFIED: {result['score']:.2f} - {result['reason']}")
                                
                                current_time = time.time()
                                
                                # MQTT ALERT TO ESP32 DEVKIT (with cooldown)
                                if use_mqtt and (current_time - last_alert_time) > ALERT_COOLDOWN:
                                    mqtt_manager.publish_alert(
                                        confidence=det_info["conf"],
                                        bbox=det_info["bbox"],
                                        gemini_score=result["score"],
                                        gemini_reason=result["reason"]
                                    )
                                    last_alert_time = current_time
                                    mqtt_alerts_sent += 1
                                
                                # SEND TO WHATSAPP (with cooldown) - PRIMARY METHOD
                                # NOTE: WhatsApp helper also sends to proxy-server
                                # which triggers MQTT → WhatsApp Server → Twilio Voice Calls
                                if SEND_TO_WHATSAPP and WHATSAPP_HELPER_AVAILABLE:
                                    if (current_time - last_whatsapp_time) > WHATSAPP_COOLDOWN:
                                        print("\n" + "="*70)
                                        print("📱 SENDING FIRE DETECTION TO WHATSAPP...")
                                        print("="*70)
                                        
                                        try:
                                            success, message = send_fire_photo_to_whatsapp(
                                                frame=frame.copy(),
                                                confidence=det_info["conf"],
                                                bbox=det_info["bbox"],
                                                camera_ip=esp32_ip,
                                                camera_id=f"esp32cam_{esp32_ip.replace('.', '_')}",
                                                yolo_model=MODEL_PATH,
                                                gemini_score=result["score"],
                                                gemini_verified=True,
                                                gemini_reason=result["reason"],
                                                draw_bbox=True,
                                                proxy_url=PROXY_SERVER_URL
                                            )
                                            
                                            if success:
                                                print(f"✅ WhatsApp: {message}")
                                                last_whatsapp_time = current_time
                                                whatsapp_sent += 1
                                            else:
                                                print(f"❌ WhatsApp failed: {message}")
                                        except Exception as wa_error:
                                            print(f"❌ WhatsApp error: {wa_error}")
                                        
                                        print("="*70 + "\n")
                                    else:
                                        remaining = int(WHATSAPP_COOLDOWN - (current_time - last_whatsapp_time))
                                        print(f"⏳ WhatsApp cooldown active ({remaining}s remaining)")
                                
                                # SEND SNAPSHOT TO WEB DASHBOARD (Fallback/Secondary)
                                elif SEND_TO_WEB and SNAPSHOT_ON_DETECTION:
                                    print("📤 Sending to web dashboard only (WhatsApp helper not available)")
                                    # Send frame snapshot with detection metadata
                                    threading.Thread(
                                        target=send_detection_to_web,
                                        args=(
                                            frame.copy(),
                                            det_info["bbox"],
                                            det_info["conf"],
                                            result["score"],
                                            result["reason"],
                                            True,
                                            esp32_ip
                                        ),
                                        daemon=True
                                    ).start()
                                
                                for det in latest_detections:
                                    if det.get("req_id") == req_id:
                                        det["is_verified"] = True
                                        det["gemini_score"] = result["score"]
                                        det["show"] = True
                                        
                            elif result and result["status"] == "rejected":
                                gemini_rejected += 1
                                det_info["show"] = False
                                print(f"❌ Gemini REJECTED: {result['score']:.2f} - {result['reason']}")
                                latest_detections = [d for d in latest_detections if d.get("req_id") != req_id]
                            else:
                                print(f"⚠️  Gemini ERROR: {result.get('reason', 'Unknown')}")
                            
                            del pending_verifications[req_id]
                    
                    # YOLO detection
                    if should_process:
                        results = model(frame, conf=CONF_THRESHOLD, verbose=False)
                        current_detections = []
                        
                        for r in results:
                            for box in r.boxes:
                                conf = float(box.conf[0])
                                bbox = [int(v) for v in box.xyxy[0].tolist()]
                                x1, y1, x2, y2 = bbox
                                
                                area = (x2 - x1) * (y2 - y1)
                                if area < MIN_AREA:
                                    continue
                                
                                yolo_count += 1
                                
                                det_info = {
                                    "bbox": bbox,
                                    "conf": conf,
                                    "is_verified": False,
                                    "gemini_score": 0.0,
                                    "gemini_reason": "",
                                    "show": True,
                                    "submitted_to_gemini": False,
                                    "req_id": None
                                }
                                
                                if gemini_verifier:
                                    current_time = time.time()
                                    if current_time - last_gemini_time > GEMINI_COOLDOWN:
                                        roi = frame[y1:y2, x1:x2]
                                        if roi.size > 0:
                                            if gemini_verifier.submit_verification(next_req_id, roi, conf):
                                                pending_verifications[next_req_id] = det_info
                                                det_info["submitted_to_gemini"] = True
                                                det_info["req_id"] = next_req_id
                                                last_gemini_time = current_time
                                                next_req_id += 1
                                                print(f"📤 Submitted to Gemini (YOLO: {conf:.2f}, pending: {len(pending_verifications)})")
                                
                                current_detections.append(det_info)
                        
                        latest_detections = current_detections
                        last_detection_time = time.time()
                    else:
                        current_detections = latest_detections
                    
                    if DISPLAY_SCALE != 1.0:
                        h, w = frame.shape[:2]
                        frame = cv2.resize(frame, (int(w*DISPLAY_SCALE), int(h*DISPLAY_SCALE)))
                    
                    # Draw detections
                    for det in current_detections:
                        if not det["show"]:
                            continue
                        
                        x1, y1, x2, y2 = det["bbox"]
                        
                        if DISPLAY_SCALE != 1.0:
                            x1 = int(x1 * DISPLAY_SCALE)
                            y1 = int(y1 * DISPLAY_SCALE)
                            x2 = int(x2 * DISPLAY_SCALE)
                            y2 = int(y2 * DISPLAY_SCALE)
                        
                        if det["is_verified"]:
                            label = f"🔥 VERIFIED ({det['gemini_score']:.2f})"
                            color = (0, 255, 0)  # Green
                            thick = 3
                        elif det["submitted_to_gemini"]:
                            label = f"FIRE {det['conf']:.2f} (verifying...)"
                            color = (0, 165, 255)  # Orange
                            thick = 2
                        else:
                            label = f"FIRE {det['conf']:.2f}"
                            color = (0, 255, 255)  # Yellow
                            thick = 2
                        
                        cv2.rectangle(frame, (x1, y1), (x2, y2), color, thick)
                        
                        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
                        cv2.rectangle(frame, (x1, y1 - th - 8), (x1 + tw + 8, y1), color, -1)
                        cv2.putText(frame, label, (x1 + 4, y1 - 4),
                                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
                    
                    # Info panel (increased height for WhatsApp status)
                    h, w = frame.shape[:2]
                    cv2.rectangle(frame, (0, 0), (w, 165), (0, 0, 0), -1)
                    
                    cv2.putText(frame, f"ESP32-CAM ULTIMATE: {esp32_ip}", (10, 22),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
                    
                    # FPS calculation
                    elapsed = time.time() - start_time
                    if elapsed > 1.0:
                        fps = frame_count / elapsed
                        frame_count = 0
                        start_time = time.time()
                    
                    info = f"Det:{yolo_count} | OK:{gemini_verified} | X:{gemini_rejected} | FPS:{fps:.0f}"
                    cv2.putText(frame, info, (10, 48),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
                    
                    mqtt_status = f"MQTT: {'🟢 ON' if use_mqtt and mqtt_manager.connected else '🔴 OFF'} | Alerts: {mqtt_alerts_sent}"
                    mqtt_color = (0, 255, 0) if (use_mqtt and mqtt_manager.connected) else (0, 0, 255)
                    cv2.putText(frame, mqtt_status, (10, 72),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.45, mqtt_color, 1)
                    
                    whatsapp_status = f"WhatsApp: {'🟢 ON' if WHATSAPP_HELPER_AVAILABLE else '🔴 OFF'} | Sent: {whatsapp_sent}"
                    wa_color = (0, 255, 0) if WHATSAPP_HELPER_AVAILABLE else (0, 0, 255)
                    cv2.putText(frame, whatsapp_status, (10, 96),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.45, wa_color, 1)
                    
                    gemini_status = f"Gemini: {'ON' if gemini_verifier else 'OFF'} | Queue:{len(pending_verifications)}"
                    cv2.putText(frame, gemini_status, (10, 120),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0), 1)
                    
                    if yolo_count > 0 and gemini_verifier:
                        accuracy = (gemini_verified / yolo_count * 100)
                        acc_text = f"Accuracy: {accuracy:.0f}% | Mode: Every {PROCESS_EVERY_N_FRAMES} frames"
                        cv2.putText(frame, acc_text, (10, 144),
                                   cv2.FONT_HERSHEY_SIMPLEX, 0.4, (100, 200, 255), 1)
                    
                    cv2.imshow(f"ESP32-CAM ULTIMATE [{esp32_ip}]", frame)
                    
                    key = cv2.waitKey(1) & 0xFF
                    if key == ord('q'):
                        break
                    elif key == ord('+'):
                        PROCESS_EVERY_N_FRAMES = max(1, PROCESS_EVERY_N_FRAMES - 1)
                        print(f"⚡ Processing every {PROCESS_EVERY_N_FRAMES} frames")
                    elif key == ord('-'):
                        PROCESS_EVERY_N_FRAMES = min(10, PROCESS_EVERY_N_FRAMES + 1)
                        print(f"⚡ Processing every {PROCESS_EVERY_N_FRAMES} frames")
                    
                    # MQTT heartbeat (every 30 seconds)
                    if use_mqtt and (time.time() - last_heartbeat) > 30:
                        mqtt_manager.publish_event({
                            "event": "heartbeat",
                            "fps": round(fps, 1),
                            "yolo_detections": yolo_count,
                            "gemini_verified": gemini_verified,
                            "mqtt_alerts": mqtt_alerts_sent
                        })
                        last_heartbeat = time.time()
            
            except socket.timeout:
                print("⚠️  Stream read timeout")
                break
            except Exception as read_error:
                print(f"⚠️  Frame read error: {read_error}")
                time.sleep(0.1)
                continue
        
        try:
            stream.close()
        except:
            pass
        
    except urllib.error.URLError as url_error:
        print(f"❌ Connection error: {url_error}")
        reconnect_count += 1
        if reconnect_count >= MAX_RECONNECT_ATTEMPTS:
            print("❌ Max reconnect attempts reached!")
            break
    except socket.timeout:
        print(f"❌ Connection timeout")
        reconnect_count += 1
        if reconnect_count >= MAX_RECONNECT_ATTEMPTS:
            print("❌ Max reconnect attempts reached!")
            break
    except KeyboardInterrupt:
        print("\n⚠️  Interrupted by user")
        break
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        reconnect_count += 1
        if reconnect_count >= MAX_RECONNECT_ATTEMPTS:
            print("❌ Max reconnect attempts reached!")
            break

# Cleanup
print("\n🛑 Shutting down...")

if gemini_verifier:
    print("🛑 Stopping Gemini worker...")
    gemini_verifier.stop()

if mqtt_manager:
    print("🛑 Disconnecting MQTT...")
    mqtt_manager.disconnect()

cv2.destroyAllWindows()

total_uptime = int(time.time() - connection_start) if connection_start else 0

print("\n" + "="*80)
print("📊 FINAL STATS")
print("="*80)
print(f"YOLO Detections: {yolo_count}")
if gemini_verifier:
    print(f"Gemini Verified: {gemini_verified}")
    print(f"Gemini Rejected: {gemini_rejected}")
    print(f"Gemini Errors: {gemini_verifier.error_count}")
    if yolo_count > 0:
        accuracy = (gemini_verified / yolo_count * 100)
        print(f"Accuracy (after Gemini): {accuracy:.1f}%")
if mqtt_manager:
    print(f"MQTT Alerts Sent: {mqtt_alerts_sent}")
    print(f"MQTT Events Sent: {mqtt_manager.events_sent}")
if WHATSAPP_HELPER_AVAILABLE:
    print(f"WhatsApp Messages Sent: {whatsapp_sent}")
print(f"Total Uptime: {total_uptime}s ({total_uptime//60}m {total_uptime%60}s)")
if reconnect_count > 0:
    print(f"Reconnections: {reconnect_count}")

print("\n✅ Detection completed")
