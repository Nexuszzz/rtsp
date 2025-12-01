import { useState } from 'react'
import ESP32CamStream from '../components/ESP32CamStream'
import { Camera, Grid3x3, Maximize2, Settings, Info } from 'lucide-react'

export default function LiveStream() {
  const [viewMode, setViewMode] = useState<'single' | 'grid'>('single')
  const [showInfo, setShowInfo] = useState(true)

  return (
    <main className="min-h-screen bg-gradient-to-br from-gray-50 to-gray-100 dark:from-gray-900 dark:to-gray-800 py-8">
      <div className="max-w-[1920px] mx-auto px-4 sm:px-6 lg:px-8">
        
        {/* Header Section */}
        <div className="mb-8">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-3">
              <div className="p-3 bg-gradient-to-br from-red-500 to-orange-600 rounded-xl shadow-lg">
                <Camera className="w-8 h-8 text-white" />
              </div>
              <div>
                <h1 className="text-3xl font-bold text-gray-900 dark:text-white">
                  ESP32-CAM Live Stream
                </h1>
                <p className="text-gray-600 dark:text-gray-400 mt-1">
                  Real-time Fire Detection with AI-Powered Computer Vision
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <button
                onClick={() => setShowInfo(!showInfo)}
                className={`p-2 rounded-lg transition-all ${
                  showInfo 
                    ? 'bg-blue-500 text-white shadow-lg' 
                    : 'bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700'
                }`}
                title="Toggle Info Panel"
              >
                <Info className="w-5 h-5" />
              </button>

              <button
                onClick={() => setViewMode('single')}
                className={`p-2 rounded-lg transition-all ${
                  viewMode === 'single'
                    ? 'bg-blue-500 text-white shadow-lg'
                    : 'bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700'
                }`}
                title="Single View"
              >
                <Maximize2 className="w-5 h-5" />
              </button>

              <button
                onClick={() => setViewMode('grid')}
                className={`p-2 rounded-lg transition-all ${
                  viewMode === 'grid'
                    ? 'bg-blue-500 text-white shadow-lg'
                    : 'bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700'
                }`}
                title="Grid View"
              >
                <Grid3x3 className="w-5 h-5" />
              </button>
            </div>
          </div>

          {/* Info Panel */}
          {showInfo && (
            <div className="bg-gradient-to-r from-blue-50 to-indigo-50 dark:from-blue-900/20 dark:to-indigo-900/20 border border-blue-200 dark:border-blue-800 rounded-xl p-6 shadow-sm">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                <div className="flex items-start gap-3">
                  <div className="p-2 bg-blue-500 rounded-lg">
                    <Camera className="w-5 h-5 text-white" />
                  </div>
                  <div>
                    <h3 className="font-semibold text-gray-900 dark:text-white mb-1">
                      Live Streaming
                    </h3>
                    <p className="text-sm text-gray-600 dark:text-gray-400">
                      Real-time MJPEG stream dari ESP32-CAM dengan latency rendah (&lt;300ms)
                    </p>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <div className="p-2 bg-red-500 rounded-lg">
                    <Settings className="w-5 h-5 text-white" />
                  </div>
                  <div>
                    <h3 className="font-semibold text-gray-900 dark:text-white mb-1">
                      AI Fire Detection
                    </h3>
                    <p className="text-sm text-gray-600 dark:text-gray-400">
                      YOLOv10 model untuk deteksi api real-time dengan accuracy 85-95%
                    </p>
                  </div>
                </div>

                <div className="flex items-start gap-3">
                  <div className="p-2 bg-green-500 rounded-lg">
                    <Maximize2 className="w-5 h-5 text-white" />
                  </div>
                  <div>
                    <h3 className="font-semibold text-gray-900 dark:text-white mb-1">
                      Smart Controls
                    </h3>
                    <p className="text-sm text-gray-600 dark:text-gray-400">
                      Fullscreen, snapshot, quality settings, dan auto-reconnect
                    </p>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Stream Container */}
        {viewMode === 'single' ? (
          <div className="mb-8">
            <ESP32CamStream />
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-8">
            <ESP32CamStream />
            <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-xl p-6 border border-gray-200 dark:border-gray-700">
              <div className="flex items-center justify-center h-full text-gray-400 dark:text-gray-600">
                <div className="text-center">
                  <Camera className="w-16 h-16 mx-auto mb-4 opacity-50" />
                  <p className="text-lg font-medium">Camera 2</p>
                  <p className="text-sm mt-2">Not configured yet</p>
                  <button className="mt-4 px-4 py-2 bg-blue-500 text-white rounded-lg hover:bg-blue-600 transition-colors">
                    Add Camera
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Statistics Section */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-lg p-6 border border-gray-200 dark:border-gray-700">
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-sm font-medium text-gray-600 dark:text-gray-400">
                Total Detections
              </h3>
              <div className="w-2 h-2 bg-green-500 rounded-full animate-pulse"></div>
            </div>
            <p className="text-3xl font-bold text-gray-900 dark:text-white">127</p>
            <p className="text-sm text-gray-500 dark:text-gray-500 mt-1">
              +12 today
            </p>
          </div>

          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-lg p-6 border border-gray-200 dark:border-gray-700">
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-sm font-medium text-gray-600 dark:text-gray-400">
                Average Confidence
              </h3>
            </div>
            <p className="text-3xl font-bold text-gray-900 dark:text-white">89.5%</p>
            <p className="text-sm text-gray-500 dark:text-gray-500 mt-1">
              High accuracy
            </p>
          </div>

          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-lg p-6 border border-gray-200 dark:border-gray-700">
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-sm font-medium text-gray-600 dark:text-gray-400">
                Stream Uptime
              </h3>
            </div>
            <p className="text-3xl font-bold text-gray-900 dark:text-white">99.2%</p>
            <p className="text-sm text-gray-500 dark:text-gray-500 mt-1">
              Excellent
            </p>
          </div>

          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-lg p-6 border border-gray-200 dark:border-gray-700">
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-sm font-medium text-gray-600 dark:text-gray-400">
                Avg Response Time
              </h3>
            </div>
            <p className="text-3xl font-bold text-gray-900 dark:text-white">245ms</p>
            <p className="text-sm text-gray-500 dark:text-gray-500 mt-1">
              Low latency
            </p>
          </div>
        </div>

        {/* Recent Detections Timeline */}
        <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-xl p-6 border border-gray-200 dark:border-gray-700">
          <h2 className="text-xl font-bold text-gray-900 dark:text-white mb-6 flex items-center gap-2">
            <div className="w-1 h-6 bg-gradient-to-b from-red-500 to-orange-500 rounded-full"></div>
            Recent Fire Detections
          </h2>

          <div className="space-y-4">
            {[
              { time: '10:30:45', confidence: 92, location: 'Camera 1', status: 'Active' },
              { time: '10:28:12', confidence: 87, location: 'Camera 1', status: 'Resolved' },
              { time: '10:15:33', confidence: 94, location: 'Camera 1', status: 'Resolved' },
              { time: '09:45:21', confidence: 89, location: 'Camera 1', status: 'Resolved' },
            ].map((detection, index) => (
              <div
                key={index}
                className="flex items-center justify-between p-4 bg-gray-50 dark:bg-gray-700/50 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-700 transition-colors"
              >
                <div className="flex items-center gap-4">
                  <div className={`p-2 rounded-lg ${
                    detection.status === 'Active' 
                      ? 'bg-red-500 animate-pulse' 
                      : 'bg-gray-400'
                  }`}>
                    <Camera className="w-5 h-5 text-white" />
                  </div>
                  <div>
                    <p className="font-medium text-gray-900 dark:text-white">
                      Fire Detected - {detection.confidence}% confidence
                    </p>
                    <p className="text-sm text-gray-600 dark:text-gray-400">
                      {detection.location} • {detection.time}
                    </p>
                  </div>
                </div>
                <span className={`px-3 py-1 rounded-full text-sm font-medium ${
                  detection.status === 'Active'
                    ? 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400'
                    : 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400'
                }`}>
                  {detection.status}
                </span>
              </div>
            ))}
          </div>
        </div>

      </div>
    </main>
  )
}
