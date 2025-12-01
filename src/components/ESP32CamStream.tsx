import { useState, useEffect, useRef, useCallback } from 'react';
import { useTelemetryStore } from '../store/useTelemetryStore';
import { useMqttClient } from '../hooks/useMqttClient';
import {
  Camera,
  Video,
  VideoOff,
  Maximize2,
  Minimize2,
  RefreshCw,
  AlertTriangle,
  AlertCircle,
  Wifi,
  WifiOff,
  Play,
  Pause,
  RotateCcw,
  Settings,
  Flame,
  Zap,
  ImageIcon,
  Monitor,
  TrendingUp,
  Clock,
  Network,
} from 'lucide-react';

interface StreamConfig {
  url: string;
  quality: 'low' | 'medium' | 'high';
  fps: number;
  enabled: boolean;
  resolution: string;
  autoReconnect: boolean;
  reconnectDelay: number;
}

interface DetectionOverlay {
  bbox: { x: number, y: number, width: number, height: number };
  confidence: number;
  timestamp: number;
  geminiScore?: number;
}

interface StreamStats {
  fps: number;
  latency: number;
  bytesReceived: number;
  lastFrameTime: number;
  connectionTime: number;
  reconnectCount: number;
}

// Load config from localStorage or use defaults
const getInitialConfig = (): StreamConfig => {
  const saved = localStorage.getItem('esp32cam_config');
  if (saved) {
    try {
      const parsed = JSON.parse(saved);
      return {
        url: parsed.url || 'http://10.148.218.219:81/stream',
        quality: parsed.quality || 'medium',
        fps: parsed.fps || 15,
        enabled: parsed.enabled !== false,
        resolution: parsed.resolution || '640x480',
        autoReconnect: parsed.autoReconnect !== false,
        reconnectDelay: parsed.reconnectDelay || 3000,
      };
    } catch (e) {
      console.warn('Failed to parse saved ESP32-CAM config, using defaults');
    }
  }

  // Fallback defaults
  return {
    url: 'http://10.148.218.219:81/stream',
    quality: 'medium',
    fps: 15,
    enabled: true,
    resolution: '640x480',
    autoReconnect: true,
    reconnectDelay: 3000,
  };
};

export default function ESP32CamStream() {
  // Get MQTT hook and fire detections
  useMqttClient(); // For future MQTT features
  const fireDetections = useTelemetryStore(state => state.fireDetections);

  // Stream states
  const [isStreaming, setIsStreaming] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [streamError, setStreamError] = useState<string | null>(null);
  const [isConnected, setIsConnected] = useState(false);
  const [retryCount, setRetryCount] = useState(0);

  // Settings
  const [showSettings, setShowSettings] = useState(false);
  const [config, setConfig] = useState<StreamConfig>(getInitialConfig());

  // Stream statistics
  const [streamStats, setStreamStats] = useState<StreamStats>({
    fps: 0,
    latency: 0,
    bytesReceived: 0,
    lastFrameTime: 0,
    connectionTime: 0,
    reconnectCount: 0,
  });

  // Performance monitoring
  const [showPerformancePanel, setShowPerformancePanel] = useState(false);
  const [frameCount, setFrameCount] = useState(0);
  const [startTime, setStartTime] = useState(Date.now());

  // Detection overlay
  const [detections, setDetections] = useState<DetectionOverlay[]>([]);
  const [showDetectionOverlay, setShowDetectionOverlay] = useState(true);

  // Refs
  const streamRef = useRef<HTMLImageElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const fpsIntervalRef = useRef<NodeJS.Timeout>();
  const lastFrameTimeRef = useRef<number>(0);
  const streamWatchdogRef = useRef<NodeJS.Timeout>();

  // Persist config to localStorage whenever it changes
  useEffect(() => {
    localStorage.setItem('esp32cam_config', JSON.stringify(config));
    console.log('💾 ESP32-CAM config saved to localStorage:', config.url);
  }, [config]);

  // Watchdog timer to detect stream freeze
  useEffect(() => {
    if (!isStreaming) {
      if (streamWatchdogRef.current) {
        clearInterval(streamWatchdogRef.current);
      }
      return;
    }

    // Check every 5 seconds if stream is still receiving frames
    streamWatchdogRef.current = setInterval(() => {
      const timeSinceLastFrame = Date.now() - lastFrameTimeRef.current;

      if (lastFrameTimeRef.current > 0 && timeSinceLastFrame > 45000) {  // 45 seconds timeout
        // No frames for 45 seconds - stream is frozen
        console.error('🚨 Stream freeze detected! No frames for', timeSinceLastFrame, 'ms');
        console.log('🔄 Attempting automatic recovery...');
        restartStream();
      } else if (timeSinceLastFrame > 20000) {  // Warning at 20 seconds
        console.warn('⚠️ Stream slow - last frame', timeSinceLastFrame, 'ms ago');
      }
    }, 5000);

    return () => {
      if (streamWatchdogRef.current) {
        clearInterval(streamWatchdogRef.current);
      }
    };
  }, [isStreaming, lastFrameTimeRef.current]);

  // Test ESP32 connection manually
  const testConnection = async () => {
    console.log('🧪 Testing ESP32-CAM connection...');
    setStreamError(null);

    try {
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), 5000);

      const startTime = Date.now();
      await fetch(config.url, {
        method: 'HEAD',
        mode: 'no-cors',
        signal: controller.signal,
      });
      clearTimeout(timeoutId);
      const latency = Date.now() - startTime;

      setIsConnected(true);
      setStreamError(null);
      alert(`✅ ESP32-CAM is reachable!\n\nLatency: ${latency}ms\nIP: ${config.url.split('//')[1]?.split(':')[0]}\n\nYou can now click "Start" to begin streaming.`);
      console.log('✅ Connection test successful! Latency:', latency, 'ms');
    } catch (err) {
      setIsConnected(false);
      setStreamError('❌ Cannot reach ESP32-CAM. Please check:\\n1. ESP32-CAM is powered on\\n2. WiFi is connected\\n3. IP address is correct\\n4. Both devices on same network\\n\\n💡 Update IP in Settings if needed!');
      alert('❌ ESP32-CAM Connection Failed!\\n\\nPlease verify:\\n1. ESP32-CAM power supply is connected\\n2. Device WiFi is active\\n3. IP address is correct\\n4. Your computer is on the same network\\n\\n💡 Click Settings (⚙️) to update IP address if it has changed!');
      console.error('❌ Connection test failed:', err);
    }
  };

  // Check stream connectivity - Simplified for ESP32-CAM
  useEffect(() => {
    if (!config.enabled) return;

    const checkConnection = async () => {
      try {
        // Simple connectivity check - just try to reach the endpoint
        // For MJPEG streams, if streaming works, connection is OK
        if (isStreaming && frameCount > 0) {
          setIsConnected(true);
          setStreamError(null);
          return;
        }

        // Try basic fetch
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 5000);

        await fetch(config.url, {
          method: 'HEAD',
          mode: 'no-cors',
          signal: controller.signal,
        });

        clearTimeout(timeoutId);
        setIsConnected(true);
        setStreamError(null);
      } catch (err) {
        // Only set disconnected if not currently streaming successfully
        if (frameCount === 0) {
          setIsConnected(false);
          console.warn('⚠️ Connection check failed (this is normal for CORS)');
        }
      }
    };

    checkConnection();
    const interval = setInterval(checkConnection, 10000); // Check every 10s

    return () => {
      clearInterval(interval);
    };
  }, [config.url, config.enabled, isStreaming, frameCount]);

  // Handle stream start/stop
  const toggleStream = () => {
    if (isStreaming) {
      stopStream();
    } else {
      startStream();
    }
  };

  const startStream = () => {
    if (!streamRef.current) {
      console.error('❌ streamRef.current is null!');
      return;
    }

    console.log('🎥 Starting ESP32-CAM stream:', config.url);
    console.log('📍 streamRef exists:', !!streamRef.current);
    console.log('🔧 Config enabled:', config.enabled);

    setIsStreaming(true);
    setStreamError(null);
    setIsConnected(true);
    setFrameCount(0);
    setStartTime(Date.now());

    // Direct URL assignment for MJPEG streams
    // No cache-busting needed - MJPEG is already non-cached
    streamRef.current.src = config.url;

    console.log('✅ Stream URL set to img.src');
  };

  const stopStream = () => {
    if (streamRef.current) {
      streamRef.current.src = '';
    }
    setIsStreaming(false);
  };

  const restartStream = () => {
    console.log('🔄 Restarting stream...');
    setRetryCount(0); // Reset retry counter
    setStreamError(null);
    stopStream();
    setTimeout(startStream, 500);
  };

  // Handle stream errors
  const handleStreamError = (e: any) => {
    console.warn('⚠️ Stream error event triggered (may be normal for MJPEG)');

    // For MJPEG streams, onError can be triggered during normal operation
    // Only treat as real error if no frames received recently
    const timeSinceLastFrame = Date.now() - lastFrameTimeRef.current;
    const isRealError = lastFrameTimeRef.current > 0 && timeSinceLastFrame > 10000; // 10 seconds

    if (!isRealError && lastFrameTimeRef.current > 0) {
      console.log('✅ Ignoring error - frames still flowing (last frame:', timeSinceLastFrame, 'ms ago)');
      return; // Ignore sporadic errors if stream is working
    }

    console.error('❌ Real stream error detected:', e);
    console.error('📍 Current URL:', streamRef.current?.src);
    console.error('🔢 Retry count:', retryCount);
    console.error('⏰ Time since last frame:', timeSinceLastFrame, 'ms');

    // More descriptive error message
    const errorMsg = lastFrameTimeRef.current === 0
      ? '⚠️ Cannot connect to ESP32-CAM. Please check:\n1. ESP32-CAM is powered on\n2. WiFi is connected\n3. IP address is correct (10.148.218.219)'
      : '⚠️ Connection lost to ESP32-CAM. Device may have disconnected or crashed.';

    setStreamError(errorMsg);

    // Stop aggressive retries after multiple connection timeouts
    if (retryCount >= 10 && timeSinceLastFrame > 30000) {  // 10 retries, 30s timeout
      console.error('🛑 ESP32-CAM not responding - stopping retries');
      setIsStreaming(false);
      setStreamError('❌ ESP32-CAM is offline or not responding after 10 attempts.\n\nPlease:\n1. Reset the ESP32-CAM device\n2. Check power supply\n3. Verify IP address in Settings\n4. Click "Test Connection" before starting');
      return;
    }

    // Auto-retry with exponential backoff
    if (config.autoReconnect && retryCount < 10) {
      const delay = Math.min(config.reconnectDelay * (1 + retryCount * 0.5), 10000); // Max 10s delay
      console.log(`⏳ Scheduling retry ${retryCount + 1}/10 in ${delay}ms...`);

      setTimeout(() => {
        console.log(`🔄 Auto-retry attempt ${retryCount + 1}/10...`);
        setRetryCount(prev => prev + 1);
        if (streamRef.current && config.enabled) {
          // Force reload by setting empty then setting URL again
          console.log('🔄 Forcing stream reload...');
          streamRef.current.src = '';
          setTimeout(() => {
            if (streamRef.current) {
              console.log('🔄 Setting URL again:', config.url);
              streamRef.current.src = config.url;
            }
          }, 200);
        }
      }, delay);
    } else if (retryCount >= 10) {
      console.error('🛑 Max retry attempts reached');
      setIsStreaming(false);
      setStreamError('❌ Max retries reached. ESP32-CAM is not responding.\nPlease reset the device and click "Start" again.');
    }
  };

  // Handle stream load success with FPS calculation
  const handleStreamLoad = useCallback(() => {
    const now = Date.now();
    console.log('✅ Stream frame loaded successfully at', new Date(now).toLocaleTimeString());
    console.log('📊 Frame count:', frameCount + 1);
    console.log('🎯 Stream URL:', streamRef.current?.src);

    setStreamError(null);
    setRetryCount(0); // Reset retry count on successful load
    setIsConnected(true);

    // Calculate FPS
    if (lastFrameTimeRef.current > 0) {
      const frameDelta = now - lastFrameTimeRef.current;
      const currentFps = 1000 / frameDelta;

      setStreamStats(prev => ({
        ...prev,
        fps: Math.round(currentFps * 10) / 10,
        latency: frameDelta,
        lastFrameTime: now,
      }));
    }
    lastFrameTimeRef.current = now;

    // Increment frame count
    setFrameCount(prev => prev + 1);
  }, [frameCount]);

  // Monitor stream performance
  useEffect(() => {
    if (!isStreaming) return;

    // Calculate average FPS every second
    fpsIntervalRef.current = setInterval(() => {
      const elapsed = (Date.now() - startTime) / 1000;
      const avgFps = frameCount / elapsed;

      setStreamStats(prev => ({
        ...prev,
        fps: Math.round(avgFps * 10) / 10,
      }));
    }, 1000);

    return () => {
      if (fpsIntervalRef.current) {
        clearInterval(fpsIntervalRef.current);
      }
    };
  }, [isStreaming, frameCount, startTime]);

  // Reset performance counters when stream starts
  useEffect(() => {
    if (isStreaming) {
      setFrameCount(0);
      setStartTime(Date.now());
      setStreamStats(prev => ({
        ...prev,
        connectionTime: Date.now(),
        reconnectCount: retryCount,
      }));
    }
  }, [isStreaming, retryCount]);

  // Fullscreen toggle
  const toggleFullscreen = () => {
    if (!containerRef.current) return;

    if (!document.fullscreenElement) {
      containerRef.current.requestFullscreen();
      setIsFullscreen(true);
    } else {
      document.exitFullscreen();
      setIsFullscreen(false);
    }
  };

  // Take snapshot
  const takeSnapshot = () => {
    if (!streamRef.current) return;

    const canvas = document.createElement('canvas');
    canvas.width = streamRef.current.naturalWidth;
    canvas.height = streamRef.current.naturalHeight;

    const ctx = canvas.getContext('2d');
    if (ctx) {
      ctx.drawImage(streamRef.current, 0, 0);

      const link = document.createElement('a');
      link.download = `esp32cam_${new Date().getTime()}.jpg`;
      link.href = canvas.toDataURL('image/jpeg');
      link.click();
    }
  };

  // Mock detection overlay (replace with real MQTT data)
  useEffect(() => {
    if (!isStreaming || !showDetectionOverlay) {
      setDetections([])
      return
    }

    // Use real fire detection data from store
    // Convert last detection to overlay format (if active and recent)
    const lastDetection = fireDetections[0]

    if (lastDetection && lastDetection.status === 'active') {
      const age = Date.now() - lastDetection.timestamp.getTime()

      // Show detection if less than 10 seconds old
      if (age < 10000) {
        // Calculate percentages from absolute bbox coordinates
        // Assuming typical ESP32-CAM resolution of 640x480
        const frameWidth = 640
        const frameHeight = 480

        const detection: DetectionOverlay = {
          bbox: {
            x: (lastDetection.bbox.x1 / frameWidth) * 100,
            y: (lastDetection.bbox.y1 / frameHeight) * 100,
            width: ((lastDetection.bbox.x2 - lastDetection.bbox.x1) / frameWidth) * 100,
            height: ((lastDetection.bbox.y2 - lastDetection.bbox.y1) / frameHeight) * 100,
          },
          confidence: lastDetection.confidence,
          timestamp: lastDetection.timestamp.getTime(),
          geminiScore: lastDetection.geminiScore,
        }

        setDetections([detection])
      } else {
        setDetections([])
      }
    } else {
      setDetections([])
    }
  }, [isStreaming, showDetectionOverlay, fireDetections])

  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl shadow-lg p-6">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-3">
          <div className="p-2 bg-blue-100 dark:bg-blue-900/30 rounded-lg">
            <Video className="w-6 h-6 text-blue-600 dark:text-blue-400" />
          </div>
          <div>
            <h2 className="text-xl font-bold text-gray-900 dark:text-white">
              📹 ESP32-CAM Live Stream
            </h2>
            <p className="text-sm text-gray-600 dark:text-gray-400 flex items-center gap-2">
              {isConnected ? (
                <>
                  <Wifi className="w-4 h-4 text-green-500" />
                  <span className="text-green-600">Connected</span>
                </>
              ) : (
                <>
                  <WifiOff className="w-4 h-4 text-red-500" />
                  <span className="text-red-600">Disconnected</span>
                </>
              )}
            </p>
          </div>
        </div>

        {/* Controls */}
        <div className="flex items-center gap-2 flex-wrap">
          {/* Detection Overlay Toggle */}
          <button
            onClick={() => setShowDetectionOverlay(!showDetectionOverlay)}
            className={`p-2 rounded-lg transition-all ${showDetectionOverlay
              ? 'bg-orange-500 text-white shadow-lg shadow-orange-500/30'
              : 'bg-gray-100 dark:bg-gray-700 text-gray-600 hover:bg-gray-200 dark:hover:bg-gray-600'
              }`}
            title="Toggle Fire Detection Overlay"
          >
            <Flame className="w-5 h-5" />
          </button>

          {/* Performance Panel Toggle */}
          <button
            onClick={() => setShowPerformancePanel(!showPerformancePanel)}
            disabled={!isStreaming}
            className={`p-2 rounded-lg transition-all ${showPerformancePanel
              ? 'bg-indigo-500 text-white shadow-lg shadow-indigo-500/30'
              : 'bg-gray-100 dark:bg-gray-700 text-gray-600 hover:bg-gray-200 dark:hover:bg-gray-600'
              } disabled:opacity-50 disabled:cursor-not-allowed`}
            title="Toggle Performance Metrics"
          >
            <TrendingUp className="w-5 h-5" />
          </button>

          {/* Snapshot */}
          <button
            onClick={takeSnapshot}
            disabled={!isStreaming}
            className="p-2 bg-gray-100 dark:bg-gray-700 hover:bg-gray-200 dark:hover:bg-gray-600 rounded-lg disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            title="Take Snapshot (Download)"
          >
            <Camera className="w-5 h-5 text-gray-700 dark:text-gray-300" />
          </button>

          {/* Restart */}
          <button
            onClick={restartStream}
            disabled={!isStreaming}
            className="p-2 bg-gray-100 dark:bg-gray-700 hover:bg-gray-200 dark:hover:bg-gray-600 rounded-lg disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            title="Restart Stream"
          >
            <RotateCcw className="w-5 h-5 text-gray-700 dark:text-gray-300" />
          </button>

          {/* Test Connection */}
          <button
            onClick={testConnection}
            disabled={isStreaming}
            className="p-2 bg-yellow-100 dark:bg-yellow-900/30 hover:bg-yellow-200 dark:hover:bg-yellow-900/50 rounded-lg disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            title="Test ESP32-CAM Connection"
          >
            <Network className="w-5 h-5 text-yellow-700 dark:text-yellow-300" />
          </button>

          {/* Settings */}
          <button
            onClick={() => setShowSettings(!showSettings)}
            className={`p-2 rounded-lg transition-all ${showSettings
              ? 'bg-blue-500 text-white shadow-lg shadow-blue-500/30'
              : 'bg-gray-100 dark:bg-gray-700 text-gray-600 hover:bg-gray-200 dark:hover:bg-gray-600'
              }`}
            title="Stream Configuration"
          >
            <Settings className="w-5 h-5" />
          </button>

          {/* Fullscreen */}
          <button
            onClick={toggleFullscreen}
            className="p-2 bg-gray-100 dark:bg-gray-700 hover:bg-gray-200 dark:hover:bg-gray-600 rounded-lg transition-colors"
            title="Toggle Fullscreen"
          >
            {isFullscreen ? (
              <Minimize2 className="w-5 h-5 text-gray-700 dark:text-gray-300" />
            ) : (
              <Maximize2 className="w-5 h-5 text-gray-700 dark:text-gray-300" />
            )}
          </button>

          {/* Start/Stop */}
          <button
            onClick={toggleStream}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg font-medium transition-all shadow-lg ${isStreaming
              ? 'bg-gradient-to-r from-red-600 to-red-500 hover:from-red-700 hover:to-red-600 text-white shadow-red-500/30'
              : 'bg-gradient-to-r from-green-600 to-green-500 hover:from-green-700 hover:to-green-600 text-white shadow-green-500/30'
              }`}
          >
            {isStreaming ? (
              <>
                <Pause className="w-4 h-4" />
                <span className="hidden sm:inline">Stop</span>
              </>
            ) : (
              <>
                <Play className="w-4 h-4" />
                <span className="hidden sm:inline">Start</span>
              </>
            )}
          </button>
        </div>
      </div>

      {/* Settings Panel */}
      {showSettings && (
        <div className="mb-4 p-4 bg-gray-50 dark:bg-gray-700/50 rounded-lg">
          <h3 className="font-semibold text-gray-900 dark:text-white mb-3 flex items-center gap-2">
            <Settings className="w-5 h-5" />
            Stream Configuration
          </h3>

          <div className="space-y-4">
            {/* Stream URL */}
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                📡 ESP32-CAM IP Address or Stream URL
              </label>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={config.url}
                  onChange={(e) => setConfig({ ...config, url: e.target.value })}
                  className="flex-1 px-3 py-2 bg-white dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded-lg text-sm font-mono"
                  placeholder="10.156.227.219 or http://10.156.227.219:81/stream"
                />
                <button
                  onClick={() => {
                    window.open(config.url, '_blank');
                  }}
                  className="px-3 py-2 bg-blue-100 dark:bg-blue-900/30 text-blue-700 dark:text-blue-400 hover:bg-blue-200 dark:hover:bg-blue-900/50 rounded-lg text-sm font-medium transition-colors"
                  title="Test URL in new tab"
                >
                  Test
                </button>
              </div>
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                ✅ Current: {config.url}
              </p>
              <p className="text-xs text-blue-600 dark:text-blue-400 mt-1">
                💡 Tip: Enter IP address (e.g., 10.156.227.219) or full URL. Changes are auto-saved!
              </p>
            </div>

            {/* Quality & Resolution */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Quality Preset
                </label>
                <select
                  value={config.quality}
                  onChange={(e) => {
                    const quality = e.target.value as 'low' | 'medium' | 'high';
                    const resolutions = { low: '320x240', medium: '640x480', high: '1024x768' };
                    setConfig({ ...config, quality, resolution: resolutions[quality] });
                  }}
                  className="w-full px-3 py-2 bg-white dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded-lg text-sm"
                >
                  <option value="low">Low (320x240)</option>
                  <option value="medium">Medium (640x480)</option>
                  <option value="high">High (1024x768)</option>
                </select>
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Target FPS
                </label>
                <select
                  value={config.fps}
                  onChange={(e) => setConfig({ ...config, fps: parseInt(e.target.value) })}
                  className="w-full px-3 py-2 bg-white dark:bg-gray-800 border border-gray-300 dark:border-gray-600 rounded-lg text-sm"
                >
                  <option value="10">10 FPS</option>
                  <option value="15">15 FPS</option>
                  <option value="20">20 FPS</option>
                  <option value="25">25 FPS</option>
                  <option value="30">30 FPS</option>
                </select>
              </div>
            </div>

            {/* Auto Reconnect */}
            <div className="flex items-center justify-between">
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300">
                  Auto Reconnect
                </label>
                <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                  Automatically reconnect when connection lost
                </p>
              </div>
              <button
                onClick={() => setConfig({ ...config, autoReconnect: !config.autoReconnect })}
                className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${config.autoReconnect ? 'bg-blue-600' : 'bg-gray-300 dark:bg-gray-600'
                  }`}
              >
                <span
                  className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${config.autoReconnect ? 'translate-x-6' : 'translate-x-1'
                    }`}
                />
              </button>
            </div>

            {/* Reconnect Delay */}
            {config.autoReconnect && (
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                  Reconnect Delay: {config.reconnectDelay / 1000}s
                </label>
                <input
                  type="range"
                  min="1000"
                  max="10000"
                  step="1000"
                  value={config.reconnectDelay}
                  onChange={(e) => setConfig({ ...config, reconnectDelay: parseInt(e.target.value) })}
                  className="w-full"
                />
              </div>
            )}

            {/* Quick Presets */}
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                Quick Presets
              </label>
              <div className="grid grid-cols-3 gap-2">
                <button
                  onClick={() => setConfig({
                    ...config,
                    quality: 'low',
                    resolution: '320x240',
                    fps: 15,
                  })}
                  className="px-3 py-2 bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-400 text-xs font-medium rounded-lg hover:bg-green-200 dark:hover:bg-green-900/50"
                >
                  🟢 Battery Saver
                </button>
                <button
                  onClick={() => setConfig({
                    ...config,
                    quality: 'medium',
                    resolution: '640x480',
                    fps: 20,
                  })}
                  className="px-3 py-2 bg-blue-100 dark:bg-blue-900/30 text-blue-700 dark:text-blue-400 text-xs font-medium rounded-lg hover:bg-blue-200 dark:hover:bg-blue-900/50"
                >
                  ⚖️ Balanced
                </button>
                <button
                  onClick={() => setConfig({
                    ...config,
                    quality: 'high',
                    resolution: '1024x768',
                    fps: 30,
                  })}
                  className="px-3 py-2 bg-purple-100 dark:bg-purple-900/30 text-purple-700 dark:text-purple-400 text-xs font-medium rounded-lg hover:bg-purple-200 dark:hover:bg-purple-900/50"
                >
                  🚀 Max Quality
                </button>
              </div>
            </div>

            {/* Apply Button */}
            <div className="flex gap-2 pt-2">
              <button
                onClick={() => {
                  setShowSettings(false);
                  if (isStreaming) restartStream();
                }}
                className="flex-1 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-medium transition-colors"
              >
                Apply & Restart
              </button>
              <button
                onClick={() => setShowSettings(false)}
                className="px-4 py-2 bg-gray-200 dark:bg-gray-600 hover:bg-gray-300 dark:hover:bg-gray-500 text-gray-700 dark:text-gray-200 rounded-lg text-sm font-medium transition-colors"
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Performance Panel */}
      {showPerformancePanel && isStreaming && (
        <div className="mb-4 p-4 bg-gradient-to-br from-indigo-50 to-purple-50 dark:from-indigo-900/20 dark:to-purple-900/20 border border-indigo-200 dark:border-indigo-800 rounded-lg">
          <h3 className="font-semibold text-gray-900 dark:text-white mb-3 flex items-center gap-2">
            <TrendingUp className="w-5 h-5 text-indigo-600" />
            Live Performance Metrics
          </h3>

          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            {/* Real FPS */}
            <div className="bg-white dark:bg-gray-800 rounded-lg p-3">
              <div className="flex items-center gap-2 mb-1">
                <Zap className="w-4 h-4 text-yellow-500" />
                <span className="text-xs text-gray-600 dark:text-gray-400">Real FPS</span>
              </div>
              <p className="text-2xl font-bold text-gray-900 dark:text-white">
                {streamStats.fps || 0}
              </p>
              <p className="text-xs text-gray-500 mt-0.5">
                Target: {config.fps} FPS
              </p>
            </div>

            {/* Latency */}
            <div className="bg-white dark:bg-gray-800 rounded-lg p-3">
              <div className="flex items-center gap-2 mb-1">
                <Clock className="w-4 h-4 text-blue-500" />
                <span className="text-xs text-gray-600 dark:text-gray-400">Latency</span>
              </div>
              <p className="text-2xl font-bold text-gray-900 dark:text-white">
                {streamStats.latency || 0}ms
              </p>
              <p className={`text-xs mt-0.5 ${streamStats.latency < 100 ? 'text-green-600' :
                streamStats.latency < 300 ? 'text-yellow-600' : 'text-red-600'
                }`}>
                {streamStats.latency < 100 ? 'Excellent' :
                  streamStats.latency < 300 ? 'Good' : 'High'}
              </p>
            </div>

            {/* Frame Count */}
            <div className="bg-white dark:bg-gray-800 rounded-lg p-3">
              <div className="flex items-center gap-2 mb-1">
                <ImageIcon className="w-4 h-4 text-green-500" />
                <span className="text-xs text-gray-600 dark:text-gray-400">Frames</span>
              </div>
              <p className="text-2xl font-bold text-gray-900 dark:text-white">
                {frameCount}
              </p>
              <p className="text-xs text-gray-500 mt-0.5">
                Since start
              </p>
            </div>

            {/* Uptime */}
            <div className="bg-white dark:bg-gray-800 rounded-lg p-3">
              <div className="flex items-center gap-2 mb-1">
                <Network className="w-4 h-4 text-purple-500" />
                <span className="text-xs text-gray-600 dark:text-gray-400">Uptime</span>
              </div>
              <p className="text-2xl font-bold text-gray-900 dark:text-white">
                {Math.floor((Date.now() - startTime) / 1000)}s
              </p>
              <p className="text-xs text-gray-500 mt-0.5">
                Reconnects: {streamStats.reconnectCount}
              </p>
            </div>
          </div>

          {/* Performance Graph (Mock) */}
          <div className="mt-3 p-3 bg-white dark:bg-gray-800 rounded-lg">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs text-gray-600 dark:text-gray-400">FPS History</span>
              <span className={`text-xs font-medium ${streamStats.fps >= config.fps * 0.9 ? 'text-green-600' : 'text-yellow-600'
                }`}>
                {streamStats.fps >= config.fps * 0.9 ? 'Stable' : 'Unstable'}
              </span>
            </div>
            <div className="h-16 bg-gray-100 dark:bg-gray-700 rounded flex items-end gap-1 px-2 py-2">
              {Array.from({ length: 20 }).map((_, i) => {
                const height = 40 + Math.random() * 20;
                return (
                  <div
                    key={i}
                    className="flex-1 bg-gradient-to-t from-blue-500 to-blue-400 rounded-t"
                    style={{ height: `${height}%` }}
                  />
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* Stream Container */}
      <div
        ref={containerRef}
        className={`relative bg-black rounded-lg overflow-hidden ${isFullscreen ? 'h-screen' : 'aspect-video'
          }`}
      >
        {/* Stream Image - Always rendered to maintain ref */}
        <div className="relative w-full h-full">
          <img
            ref={streamRef}
            alt="ESP32-CAM MJPEG Stream"
            onError={handleStreamError}
            onLoad={handleStreamLoad}
            className={`w-full h-full object-contain bg-black ${!isStreaming ? 'hidden' : ''}`}
            style={{ imageRendering: 'auto' }}
          />

          {/* Stopped Overlay */}
          {!isStreaming && !streamError && (
            <div className="absolute inset-0 flex flex-col items-center justify-center bg-black text-white">
              <VideoOff className="w-16 h-16 mb-4 text-gray-400" />
              <p className="text-lg font-medium">Stream Stopped</p>
              <p className="text-sm text-gray-400 mt-2">Click "Start" to begin streaming</p>
            </div>
          )}

          {/* Error Overlay - Enhanced */}
          {streamError && (
            <div className="absolute inset-0 flex flex-col items-center justify-center bg-black text-white p-8">
              <div className="bg-red-900/90 border-2 border-red-500 rounded-lg p-6 max-w-md text-center backdrop-blur-sm">
                <AlertCircle className="w-16 h-16 mb-4 text-red-400 mx-auto" />
                <p className="text-lg font-bold mb-4">Connection Error</p>
                <div className="text-sm text-left space-y-2 bg-black/50 p-4 rounded">
                  {streamError.split('\n').map((line, idx) => (
                    <p key={idx} className="text-gray-200">{line}</p>
                  ))}
                </div>
                <button
                  onClick={() => {
                    setStreamError(null);
                    setRetryCount(0);
                    setIsStreaming(false);
                  }}
                  className="mt-4 px-6 py-2 bg-blue-600 hover:bg-blue-700 rounded-lg font-medium transition-colors"
                >
                  Dismiss & Retry Manually
                </button>
              </div>
            </div>
          )}

          {/* Debug Info Overlay (development) */}
          {isStreaming && streamError && (
            <div className="absolute top-16 left-4 right-4 bg-yellow-900/90 text-yellow-100 px-3 py-2 rounded-lg text-xs backdrop-blur-sm z-10">
              <p className="font-semibold">Debug Info:</p>
              <p>URL: {config.url}</p>
              <p>Retry: {retryCount}/5</p>
              <p>Auto-reconnect: {config.autoReconnect ? 'ON' : 'OFF'}</p>
              <p>Last frame: {lastFrameTimeRef.current > 0 ? `${Math.round((Date.now() - lastFrameTimeRef.current) / 1000)}s ago` : 'Never'}</p>
            </div>
          )}

          {/* Detection Overlay */}
          {isStreaming && showDetectionOverlay && detections.map((detection, idx) => (
            <div
              key={idx}
              className="absolute border-4 border-red-500 animate-pulse"
              style={{
                left: `${detection.bbox.x}%`,
                top: `${detection.bbox.y}%`,
                width: `${detection.bbox.width}%`,
                height: `${detection.bbox.height}%`,
              }}
            >
              <div className="absolute -top-8 left-0 flex gap-1">
                <div className="bg-red-500 text-white px-2 py-1 text-xs rounded font-bold flex items-center gap-1">
                  <Flame className="w-3 h-3" />
                  {(detection.confidence * 100).toFixed(0)}%
                </div>
                {detection.geminiScore && detection.geminiScore > 0.4 && (
                  <div className="bg-green-500 text-white px-2 py-1 text-xs rounded font-bold flex items-center gap-1">
                    🤖 {(detection.geminiScore * 100).toFixed(0)}%
                  </div>
                )}
              </div>
            </div>
          ))}

          {/* Stream Info Overlay */}
          {isStreaming && (
            <div className="absolute top-4 right-4 bg-black/70 text-white px-3 py-2 rounded-lg text-sm backdrop-blur-sm">
              <div className="flex items-center gap-2">
                <div className="w-2 h-2 bg-red-500 rounded-full animate-pulse"></div>
                <span>LIVE</span>
              </div>
            </div>
          )}

          {/* FPS Counter - Real-time */}
          {isStreaming && (
            <div className="absolute bottom-4 left-4 bg-black/70 text-white px-3 py-2 rounded-lg text-sm backdrop-blur-sm">
              <div className="flex items-center gap-2">
                <Zap className="w-3 h-3 text-yellow-400" />
                <span>{streamStats.fps > 0 ? streamStats.fps.toFixed(1) : config.fps} FPS</span>
              </div>
            </div>
          )}

          {/* Frame Counter */}
          {isStreaming && (
            <div className="absolute bottom-4 right-4 bg-black/70 text-white px-3 py-2 rounded-lg text-xs backdrop-blur-sm">
              Frames: {frameCount}
            </div>
          )}
        </div>

        {/* Error Overlay */}
        {streamError && !isStreaming && (
          <div className="absolute inset-0 bg-black/90 flex flex-col items-center justify-center p-6">
            <AlertTriangle className="w-16 h-16 text-red-500 mb-4 animate-pulse" />
            <p className="text-white text-lg font-bold mb-2">Stream Error</p>
            <p className="text-gray-300 text-center max-w-md mb-4">{streamError}</p>

            {/* Debug Info */}
            <div className="bg-gray-800 rounded-lg p-4 mb-4 text-left w-full max-w-md">
              <p className="text-xs text-gray-400 mb-2">Debug Information:</p>
              <div className="space-y-1 text-xs text-gray-300">
                <p>📡 URL: <span className="font-mono text-blue-400">{config.url}</span></p>
                <p>🔄 Retry: {retryCount}/5 {config.autoReconnect ? '(Auto-reconnect ON)' : '(Auto-reconnect OFF)'}</p>
                <p>📊 Frames received: {frameCount}</p>
                <p>⏱️ Reconnect delay: {config.reconnectDelay / 1000}s</p>
              </div>
            </div>

            {/* Troubleshooting Tips */}
            <div className="bg-yellow-900/30 border border-yellow-600 rounded-lg p-4 mb-4 w-full max-w-md">
              <p className="text-yellow-200 text-sm font-semibold mb-2">💡 Troubleshooting:</p>
              <ul className="text-xs text-yellow-100 space-y-1 list-disc list-inside">
                <li>Pastikan ESP32-CAM sudah booted dan powered</li>
                <li>Test URL di browser: <button onClick={() => window.open(config.url, '_blank')} className="underline text-blue-300 hover:text-blue-200">Open {config.url}</button></li>
                <li>Check WiFi connection (komputer & ESP32-CAM satu network)</li>
                <li>Verify IP address benar (check Serial Monitor)</li>
                <li>Try refresh/restart stream atau restart ESP32-CAM</li>
              </ul>
            </div>

            <div className="flex gap-2">
              <button
                onClick={() => {
                  setRetryCount(0);
                  setStreamError(null);
                  setShowSettings(true);
                }}
                className="px-4 py-2 bg-gray-700 hover:bg-gray-600 text-white rounded-lg flex items-center gap-2 transition-colors"
              >
                <Settings className="w-4 h-4" />
                Settings
              </button>
              <button
                onClick={restartStream}
                className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg flex items-center gap-2 transition-colors"
              >
                <RefreshCw className="w-4 h-4" />
                Retry Now
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Stream Info - Enhanced */}
      <div className="mt-4 grid grid-cols-2 md:grid-cols-5 gap-3">
        <div className="p-3 bg-gradient-to-br from-gray-50 to-gray-100 dark:from-gray-700/50 dark:to-gray-700/30 rounded-lg border border-gray-200 dark:border-gray-600">
          <div className="flex items-center gap-2 mb-1">
            <div className={`w-2 h-2 rounded-full animate-pulse ${isStreaming ? 'bg-green-500' : 'bg-gray-400'
              }`}></div>
            <div className="text-xs text-gray-600 dark:text-gray-400">Status</div>
          </div>
          <div className={`text-sm font-bold ${isStreaming ? 'text-green-600 dark:text-green-400' : 'text-gray-600 dark:text-gray-400'
            }`}>
            {isStreaming ? '🔴 LIVE' : '⏸️ Stopped'}
          </div>
        </div>

        <div className="p-3 bg-gradient-to-br from-blue-50 to-blue-100 dark:from-blue-900/20 dark:to-blue-900/10 rounded-lg border border-blue-200 dark:border-blue-800">
          <div className="flex items-center gap-2 mb-1">
            <Monitor className="w-3 h-3 text-blue-600 dark:text-blue-400" />
            <div className="text-xs text-gray-600 dark:text-gray-400">Quality</div>
          </div>
          <div className="text-sm font-bold text-gray-900 dark:text-white capitalize">
            {config.quality}
          </div>
          <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
            {config.resolution}
          </div>
        </div>

        <div className="p-3 bg-gradient-to-br from-yellow-50 to-yellow-100 dark:from-yellow-900/20 dark:to-yellow-900/10 rounded-lg border border-yellow-200 dark:border-yellow-800">
          <div className="flex items-center gap-2 mb-1">
            <Zap className="w-3 h-3 text-yellow-600 dark:text-yellow-400" />
            <div className="text-xs text-gray-600 dark:text-gray-400">FPS</div>
          </div>
          <div className="text-sm font-bold text-gray-900 dark:text-white">
            {isStreaming ? streamStats.fps || config.fps : '--'}
          </div>
          <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
            Target: {config.fps}
          </div>
        </div>

        <div className="p-3 bg-gradient-to-br from-orange-50 to-orange-100 dark:from-orange-900/20 dark:to-orange-900/10 rounded-lg border border-orange-200 dark:border-orange-800">
          <div className="flex items-center gap-2 mb-1">
            <Flame className="w-3 h-3 text-orange-600 dark:text-orange-400" />
            <div className="text-xs text-gray-600 dark:text-gray-400">Detection</div>
          </div>
          <div className={`text-sm font-bold ${showDetectionOverlay ? 'text-orange-600 dark:text-orange-400' : 'text-gray-600 dark:text-gray-400'
            }`}>
            {showDetectionOverlay ? '✓ Active' : '✗ Disabled'}
          </div>
          <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
            AI Overlay
          </div>
        </div>

        <div className="p-3 bg-gradient-to-br from-green-50 to-green-100 dark:from-green-900/20 dark:to-green-900/10 rounded-lg border border-green-200 dark:border-green-800">
          <div className="flex items-center gap-2 mb-1">
            <Network className="w-3 h-3 text-green-600 dark:text-green-400" />
            <div className="text-xs text-gray-600 dark:text-gray-400">Connection</div>
          </div>
          <div className={`text-sm font-bold ${isConnected ? 'text-green-600 dark:text-green-400' : 'text-red-600 dark:text-red-400'
            }`}>
            {isConnected ? '✓ Online' : '✗ Offline'}
          </div>
          <div className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
            {isStreaming && streamStats.latency > 0 ? `${streamStats.latency}ms` : 'N/A'}
          </div>
        </div>
      </div>

      {/* Quick Tips - Enhanced */}
      <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-3">
        {/* Connection Tips */}
        <div className="p-4 bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-lg">
          <div className="flex items-start gap-2">
            <AlertTriangle className="w-5 h-5 text-blue-600 dark:text-blue-400 flex-shrink-0 mt-0.5" />
            <div className="text-sm text-blue-800 dark:text-blue-300">
              <p className="font-semibold mb-2 flex items-center gap-2">
                <Network className="w-4 h-4" />
                ESP32-CAM Connection
              </p>
              <ul className="list-disc list-inside space-y-1 text-xs">
                <li>Pastikan ESP32-CAM dan komputer di <strong>jaringan sama</strong></li>
                <li>Default stream: <code className="px-1 bg-blue-100 dark:bg-blue-900 rounded">http://&lt;IP&gt;:81/stream</code></li>
                <li>Port 81 untuk MJPEG streaming (bukan RTSP)</li>
                <li>Test koneksi: Buka stream URL langsung di browser</li>
                <li>Check IP via Serial Monitor Arduino IDE</li>
              </ul>
            </div>
          </div>
        </div>

        {/* Performance Tips */}
        <div className="p-4 bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800 rounded-lg">
          <div className="flex items-start gap-2">
            <TrendingUp className="w-5 h-5 text-green-600 dark:text-green-400 flex-shrink-0 mt-0.5" />
            <div className="text-sm text-green-800 dark:text-green-300">
              <p className="font-semibold mb-2 flex items-center gap-2">
                <Zap className="w-4 h-4" />
                Optimization Tips
              </p>
              <ul className="list-disc list-inside space-y-1 text-xs">
                <li><strong>Battery Saver:</strong> 320x240 @ 15 FPS (WiFi jarak jauh)</li>
                <li><strong>Balanced:</strong> 640x480 @ 20 FPS (recommended)</li>
                <li><strong>Max Quality:</strong> 1024x768 @ 30 FPS (WiFi kuat)</li>
                <li>Auto-reconnect mengatasi koneksi tidak stabil</li>
                <li>Matikan detection overlay jika tidak butuh (hemat CPU)</li>
              </ul>
            </div>
          </div>
        </div>

        {/* Detection Tips */}
        <div className="p-4 bg-orange-50 dark:bg-orange-900/20 border border-orange-200 dark:border-orange-800 rounded-lg">
          <div className="flex items-start gap-2">
            <Flame className="w-5 h-5 text-orange-600 dark:text-orange-400 flex-shrink-0 mt-0.5" />
            <div className="text-sm text-orange-800 dark:text-orange-300">
              <p className="font-semibold mb-2 flex items-center gap-2">
                <Settings className="w-4 h-4" />
                Fire Detection Features
              </p>
              <ul className="list-disc list-inside space-y-1 text-xs">
                <li>Overlay menampilkan <strong>bounding box merah</strong> real-time</li>
                <li>Confidence score dari YOLO (object detection)</li>
                <li>Gemini AI verification badge (jika tersedia)</li>
                <li>Detection hanya muncul <strong>&lt;10 detik</strong> setelah deteksi</li>
                <li>Coordinated dengan Fire Detection Gallery</li>
              </ul>
            </div>
          </div>
        </div>

        {/* Troubleshooting */}
        <div className="p-4 bg-purple-50 dark:bg-purple-900/20 border border-purple-200 dark:border-purple-800 rounded-lg">
          <div className="flex items-start gap-2">
            <Monitor className="w-5 h-5 text-purple-600 dark:text-purple-400 flex-shrink-0 mt-0.5" />
            <div className="text-sm text-purple-800 dark:text-purple-300">
              <p className="font-semibold mb-2 flex items-center gap-2">
                <Camera className="w-4 h-4" />
                Troubleshooting
              </p>
              <ul className="list-disc list-inside space-y-1 text-xs">
                <li><strong>Black screen?</strong> Check ESP32-CAM powered & booted</li>
                <li><strong>Connection lost?</strong> Verify WiFi signal strength</li>
                <li><strong>Low FPS?</strong> Pilih quality preset lebih rendah</li>
                <li><strong>High latency?</strong> Dekatkan router atau gunakan WiFi 5GHz</li>
                <li><strong>CORS error?</strong> Stream langsung dari ESP32 (no proxy)</li>
              </ul>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
