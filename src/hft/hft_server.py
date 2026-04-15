"""
HFT Layer Flask Server.

Provides REST API endpoints for the HFT layer including:
- Real-time signal generation
- HMM regime status
- Latency monitoring
- Configuration management
"""

import os
import json
from datetime import datetime
from flask import Flask, jsonify, request, Response
from threading import Thread, Lock
import time

from .websocket_manager import WebSocketManager
from .feature_engine import FeatureEngine
from .hft_processor import HFTProcessor, AggressivenessLevel
from .hft_executor import HFTEditor
from .hft_models import HMMState
from ..history import TradingHistoryRecorder


app = Flask(__name__)

# Global HFT layer state
hft_state = {
    'is_running': False,
    'hmm_state': 'neutral',
    'last_signal': None,
    'asset_delta': 0.0,
    'avg_latency_ms': 0.0,
    'total_signals': 0,
    'total_trades': 0,
    'signal_history': [],
    'latency_samples': [],
    'statistics': {
        'total_signals': 0,
        'signal_distribution': {
            'buy': 0,
            'hold': 0,
            'sell': 0
        }
    },
    'current_price': 50000.0,
    'position_btc': 0.0,
    'trading_mode': 'paper',  # Synced from main bot config
    'last_config_sync': None
}

# Lock for thread-safe state access
hft_state_lock = Lock()

# Path to shared state file - use absolute path from project root
# When running in Docker, working directory is /app, so data/ is at /app/data
STATE_FILE_PATH = os.path.join(os.getcwd(), 'data', 'bot_state.json')

# HFT components (initialized on startup)
websocket_manager = None
feature_engine = None
hft_processor = None
hft_executor = None

# HFT Dashboard HTML (embedded to avoid static file issues)
HFT_DASHBOARD_HTML = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>HFT Workload - Crypto Broker</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <link href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.10.0/font/bootstrap-icons.css" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
    <style>
        /* Light Theme */
        body {
            background-color: #f5f7fa;
            color: #333333;
        }
        .card {
            background-color: #ffffff;
            border: 1px solid #e0e0e0;
            box-shadow: 0 2px 4px rgba(0,0,0,0.08);
        }
        .card-header {
            background-color: #4a90d9;
            font-weight: bold;
            color: white;
        }
        .metric-value {
            font-size: 1.5rem;
            font-weight: bold;
            color: #2c3e50;
        }
        .metric-label {
            color: #666666;
            font-size: 0.9rem;
        }
        .status-running { color: #27ae60; }
        .status-stopped { color: #e74c3c; }
        .signal-buy { color: #27ae60; font-weight: bold; }
        .signal-sell { color: #e74c3c; font-weight: bold; }
        .signal-hold { color: #f39c12; font-weight: bold; }
        .badge-hmm-bullish { background-color: #27ae60; color: #fff; }
        .badge-hmm-bearish { background-color: #e74c3c; }
        .badge-hmm-neutral { background-color: #f39c12; color: #fff; }
        .latency-good { color: #27ae60; }
        .latency-warn { color: #f39c12; }
        .latency-bad { color: #e74c3c; }
        /* Table styling for light theme */
        .table-dark {
            background-color: #ffffff;
            color: #333333;
        }
        .table-dark th, .table-dark td {
            border-color: #dee2e6;
        }
        .table-striped tbody tr:nth-of-type(odd) {
            background-color: rgba(74, 144, 217, 0.05);
        }
        /* Custom badge colors */
        .badge-secondary {
            background-color: #6c757d;
            color: #fff;
        }
    </style>
</head>
<body>
    <div class="container-fluid py-4">
        <h1 class="mb-4"><i class="bi bi-lightning-charge"></i> HFT Workload Dashboard</h1>

        <!-- HFT Status -->
        <div class="row mb-4">
            <div class="col-md-12">
                <div class="card">
                    <div class="card-header">HFT Layer Status</div>
                    <div class="card-body">
                        <span id="hft-running" class="badge fs-5">Loading...</span>
                        <span id="hft-last-update" class="ms-3 text-muted small"></span>
                    </div>
                </div>
            </div>
        </div>

        <!-- Regime Indicator & Signal Confidence -->
        <div class="row mb-4">
            <div class="col-md-6">
                <div class="card">
                    <div class="card-header">Current HMM Regime</div>
                    <div class="card-body text-center">
                        <span id="hmm-regime-badge" class="badge badge-hmm-neutral fs-4 p-3">
                            UNKNOWN
                        </span>
                        <div class="mt-3">
                            <div class="metric-label">Regime State</div>
                        </div>
                    </div>
                </div>
            </div>
            <div class="col-md-6">
                <div class="card">
                    <div class="card-header">Signal Confidence</div>
                    <div class="card-body">
                        <div class="text-center mb-3">
                            <div id="confidence-value" class="metric-value">0%</div>
                            <div class="metric-label">Latest Signal Confidence</div>
                        </div>
                        <canvas id="confidence-gauge" height="100"></canvas>
                    </div>
                </div>
            </div>
        </div>

        <!-- Asset Accumulator & Latency -->
        <div class="row mb-4">
            <div class="col-md-6">
                <div class="card">
                    <div class="card-header">Asset Accumulator</div>
                    <div class="card-body">
                        <div class="row text-center">
                            <div class="col-md-6 mb-3">
                                <div id="asset-delta" class="metric-value">0.00000000</div>
                                <div class="metric-label">Net Asset Delta</div>
                            </div>
                            <div class="col-md-6 mb-3">
                                <div id="total-trades" class="metric-value">0</div>
                                <div class="metric-label">Total Trades</div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
            <div class="col-md-6">
                <div class="card">
                    <div class="card-header">Latency Monitor</div>
                    <div class="card-body">
                        <div class="row text-center">
                            <div class="col-md-4 mb-3">
                                <div id="avg-latency" class="metric-value">0.00</div>
                                <div class="metric-label">Avg (ms)</div>
                            </div>
                            <div class="col-md-4 mb-3">
                                <div id="max-latency" class="metric-value">0.00</div>
                                <div class="metric-label">Max (ms)</div>
                            </div>
                            <div class="col-md-4 mb-3">
                                <div id="p99-latency" class="metric-value">0.00</div>
                                <div class="metric-label">P99 (ms)</div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <!-- Recent Signals -->
        <div class="row mb-4">
            <div class="col-md-12">
                <div class="card">
                    <div class="card-header">Recent HFT Signals</div>
                    <div class="card-body">
                        <div class="table-responsive">
                            <table class="table table-dark table-striped">
                                <thead>
                                    <tr>
                                        <th>Time</th>
                                        <th>Signal</th>
                                        <th>Confidence</th>
                                        <th>Expected Return</th>
                                        <th>Latency (ms)</th>
                                        <th>Reasoning</th>
                                    </tr>
                                </thead>
                                <tbody id="hft-signal-table">
                                </tbody>
                            </table>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <!-- HFT Statistics -->
        <div class="row mb-4">
            <div class="col-md-12">
                <div class="card">
                    <div class="card-header">HFT Statistics</div>
                    <div class="card-body">
                        <div class="row text-center">
                            <div class="col-md-3 mb-3">
                                <div id="total-signals" class="metric-value">0</div>
                                <div class="metric-label">Total Signals</div>
                            </div>
                            <div class="col-md-3 mb-3">
                                <div id="buy-signals" class="metric-value signal-buy">0</div>
                                <div class="metric-label">Buy Signals</div>
                            </div>
                            <div class="col-md-3 mb-3">
                                <div id="sell-signals" class="metric-value signal-sell">0</div>
                                <div class="metric-label">Sell Signals</div>
                            </div>
                            <div class="col-md-3 mb-3">
                                <div id="hold-signals" class="metric-value signal-hold">0</div>
                                <div class="metric-label">Hold Signals</div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <!-- Trading Mode and Aggressiveness Settings -->
        <div class="row mb-4">
            <div class="col-md-12">
                <div class="card">
                    <div class="card-header">Trading Configuration</div>
                    <div class="card-body">
                        <div class="row align-items-center">
                            <div class="col-md-3">
                                <div class="metric-label">Trading Mode</div>
                                <select id="trading-mode-select" class="form-control form-control-lg" onchange="updateTradingMode()">
                                    <option value="paper">Paper Trading</option>
                                    <option value="live">Live Trading</option>
                                </select>
                            </div>
                            <div class="col-md-3">
                                <div class="metric-label">Operation Mode</div>
                                <select id="operation-mode-select" class="form-control form-control-lg" onchange="updateOperationMode()">
                                    <option value="bot">Bot Mode</option>
                                    <option value="manual">Manual Mode</option>
                                </select>
                            </div>
                            <div class="col-md-3" id="aggressiveness-container">
                                <div class="metric-label">Aggressiveness</div>
                                <select id="aggressiveness-select" class="form-control form-control-lg" onchange="updateAggressiveness()">
                                    <option value="aggressive">Aggressive</option>
                                    <option value="moderate" selected>Moderate</option>
                                    <option value="conservative">Conservative</option>
                                </select>
                            </div>
                            <div class="col-md-3">
                                <div class="metric-label">Recording Status</div>
                                <div id="recording-status" class="badge bg-secondary">Not Recording</div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <!-- Manual Mode Indicator Panel -->
        <div class="row mb-4" id="manual-mode-panel" style="display: none;">
            <div class="col-md-12">
                <div class="card border-primary">
                    <div class="card-header bg-primary text-white">
                        <i class="bi bi-lightning"></i> Manual Mode Signal Indicator
                    </div>
                    <div class="card-body">
                        <div class="row text-center">
                            <div class="col-md-4">
                                <div id="manual-signal-flag" class="badge bg-secondary fs-4 p-3">HOLD</div>
                                <div class="metric-label mt-2">Current Signal</div>
                            </div>
                            <div class="col-md-4">
                                <div id="manual-signal-confidence" class="metric-value">0%</div>
                                <div class="metric-label">Signal Confidence</div>
                            </div>
                            <div class="col-md-4">
                                <div id="manual-recommendation" class="text-muted">Waiting for signal...</div>
                                <div class="metric-label mt-2">Recommendation</div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <!-- Trading Mode Indicator -->
        <div class="row mb-4">
            <div class="col-md-12">
                <div class="card">
                    <div class="card-header">Status Information</div>
                    <div class="card-body">
                        <div class="row align-items-center">
                            <div class="col-md-4">
                                <div class="metric-label">Main Bot Status</div>
                                <span id="main-bot-status" class="text-muted">-</span>
                            </div>
                            <div class="col-md-4">
                                <div class="metric-label">Last Config Sync</div>
                                <span id="last-config-sync" class="text-muted">-</span>
                            </div>
                            <div class="col-md-4">
                                <div class="metric-label">Recording Duration</div>
                                <span id="recording-duration" class="text-muted">-</span>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <!-- Recording Controls -->
        <div class="row mb-4">
            <div class="col-md-8">
                <div class="card">
                    <div class="card-header">Trading History Recording</div>
                    <div class="card-body">
                        <p class="mb-3">Record all trading actions (bot and manual) for performance analysis and optimization suggestions.</p>
                        <div class="d-flex gap-2">
                            <button id="btn-start-recording" class="btn btn-success" onclick="startRecording()">
                                <i class="bi bi-record-circle"></i> Start Recording
                            </button>
                            <button id="btn-stop-recording" class="btn btn-danger" onclick="stopRecording()" disabled>
                                <i class="bi bi-stop-circle"></i> Stop Recording
                            </button>
                            <button id="btn-generate-report" class="btn btn-primary" onclick="generateReport()">
                                <i class="bi bi-file-earmark-text"></i> Generate Report
                            </button>
                        </div>
                        <div class="mt-3">
                            <label class="metric-label">Report Period:</label>
                            <select id="report-period" class="form-control d-inline-block w-auto">
                                <option value="1h">1 Hour</option>
                                <option value="3h">3 Hours</option>
                                <option value="6h">6 Hours</option>
                                <option value="12h">12 Hours</option>
                                <option value="18h">18 Hours</option>
                                <option value="24h">24 Hours</option>
                                <option value="day">Day</option>
                                <option value="week">Week</option>
                            </select>
                        </div>
                    </div>
                </div>
            </div>
            <div class="col-md-4">
                <div class="card">
                    <div class="card-header">Quick Actions</div>
                    <div class="card-body">
                        <button class="btn btn-outline-primary w-100 mb-2" onclick="syncWithMainBot()">
                            <i class="bi bi-arrow-repeat"></i> Sync with Main Bot
                        </button>
                        <button class="btn btn-outline-secondary w-100" onclick="resetHFTState()">
                            <i class="bi bi-arrow-counterclockwise"></i> Reset HFT State
                        </button>
                    </div>
                </div>
            </div>
        </div>

        <!-- Manual Trading Controls -->
        <div class="row mb-4">
            <div class="col-md-12">
                <div class="card">
                    <div class="card-header">Manual Trading Controls</div>
                    <div class="card-body">
                        <div class="row align-items-center">
                            <div class="col-md-3">
                                <div class="metric-label">Current Price</div>
                                <div id="current-price" class="metric-value">-</div>
                            </div>
                            <div class="col-md-3">
                                <div class="metric-label">Position (BTC)</div>
                                <div id="position-btc" class="metric-value">0.00000000</div>
                            </div>
                            <div class="col-md-2">
                                <button id="btn-buy" class="btn btn-success w-100 py-3" onclick="manualBuy()">
                                    <i class="bi bi-cart-plus"></i> BUY
                                </button>
                            </div>
                            <div class="col-md-2">
                                <button id="btn-sell" class="btn btn-danger w-100 py-3" onclick="manualSell()">
                                    <i class="bi bi-cart-dash"></i> SELL
                                </button>
                            </div>
                            <div class="col-md-2">
                                <div class="metric-label">Trade Size (USD)</div>
                                <input type="number" id="trade-size" class="form-control" value="1000" min="100" max="10000">
                            </div>
                        </div>
                        <div class="mt-3">
                            <span id="trade-result" class="badge fs-6"></span>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <!-- Control Buttons -->
        <div class="row mb-4">
            <div class="col-md-6">
                <button id="btn-start-hft" class="btn btn-primary w-100 py-2" onclick="startHFT()">
                    <i class="bi bi-play-fill"></i> Start HFT Auto-Trading
                </button>
            </div>
            <div class="col-md-6">
                <button id="btn-stop-hft" class="btn btn-warning w-100 py-2" onclick="stopHFT()">
                    <i class="bi bi-stop-fill"></i> Stop HFT Auto-Trading
                </button>
            </div>
        </div>
    </div>

    <script>
        let confidenceChart = null;
        let latencyHistory = [];
        let currentPrice = 50000.0;
        let operationMode = 'bot';
        let aggressiveness = 'moderate';

        async function loadHFTState() {
            try {
                const response = await fetch('/api/hft/state');
                const state = await response.json();
                updateHFTUI(state);
            } catch (error) {
                console.error('Failed to load HFT state:', error);
            }
        }

        // Fetch main bot status for display
        async function loadMainBotStatus() {
            try {
                const response = await fetch('/api/state');
                const state = await response.json();
                updateMainBotStatus(state);
            } catch (error) {
                console.error('Failed to load main bot state:', error);
            }
        }

        function updateMainBotStatus(state) {
            const botStatus = state.bot_status || {};
            const config = state.config || {};

            // Update trading mode dropdown
            const mode = config.mode || 'paper';
            const modeSelect = document.getElementById('trading-mode-select');
            if (modeSelect && modeSelect.value !== mode) {
                modeSelect.value = mode;
            }

            // Update main bot status
            const running = botStatus.is_running;
            const botState = botStatus.state || 'idle';
            const mainBotStatusEl = document.getElementById('main-bot-status');
            if (mainBotStatusEl) {
                mainBotStatusEl.textContent = running ? `Running (${botState})` : 'Stopped';
                mainBotStatusEl.className = running ? 'text-success' : 'text-muted';
            }

            // Update last sync time
            const lastSyncEl = document.getElementById('last-config-sync');
            if (lastSyncEl && state.last_config_sync) {
                lastSyncEl.textContent = state.last_config_sync;
            }

            // Update operation mode
            const opModeEl = document.getElementById('operation-mode-select');
            if (opModeEl) {
                operationMode = state.operation_mode || 'bot';
                opModeEl.value = operationMode;
                updateManualModePanel();
            }

            // Update aggressiveness
            const aggEl = document.getElementById('aggressiveness-select');
            if (aggEl) {
                aggressiveness = state.aggressiveness || 'moderate';
                aggEl.value = aggressiveness;
            }

            // Update recording status
            updateRecordingStatus(state);
        }

        function updateRecordingStatus(state) {
            const recordingStatus = document.getElementById('recording-status');
            const startBtn = document.getElementById('btn-start-recording');
            const stopBtn = document.getElementById('btn-stop-recording');
            const durationEl = document.getElementById('recording-duration');

            if (state.recording) {
                if (recordingStatus) {
                    recordingStatus.textContent = 'Recording...';
                    recordingStatus.className = 'badge bg-success';
                }
                if (startBtn) startBtn.disabled = true;
                if (stopBtn) stopBtn.disabled = false;

                if (state.recording_duration_seconds) {
                    const duration = formatDuration(state.recording_duration_seconds);
                    if (durationEl) durationEl.textContent = duration;
                }
            } else {
                if (recordingStatus) {
                    recordingStatus.textContent = 'Not Recording';
                    recordingStatus.className = 'badge bg-secondary';
                }
                if (startBtn) startBtn.disabled = false;
                if (stopBtn) stopBtn.disabled = true;
                if (durationEl) durationEl.textContent = '-';
            }
        }

        function formatDuration(seconds) {
            const hours = Math.floor(seconds / 3600);
            const minutes = Math.floor((seconds % 3600) / 60);
            const secs = Math.floor(seconds % 60);
            return `${hours}h ${minutes}m ${secs}s`;
        }

        // Trading mode functions
        async function updateTradingMode() {
            const mode = document.getElementById('trading-mode-select').value;
            try {
                await fetch('/api/config', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({mode: mode})
                });
                showTradeResult('success', `Trading mode changed to ${mode}`);
            } catch (error) {
                showTradeResult('danger', 'Failed to update trading mode');
            }
        }

        async function updateOperationMode() {
            operationMode = document.getElementById('operation-mode-select').value;
            updateManualModePanel();

            try {
                await fetch('/api/hft/config', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({operation_mode: operationMode})
                });
            } catch (error) {
                console.error('Failed to update operation mode:', error);
            }
        }

        async function updateAggressiveness() {
            aggressiveness = document.getElementById('aggressiveness-select').value;
            try {
                await fetch('/api/hft/config', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({aggressiveness: aggressiveness})
                });
                showTradeResult('success', `Aggressiveness set to ${aggressiveness}`);
            } catch (error) {
                console.error('Failed to update aggressiveness:', error);
            }
        }

        function updateManualModePanel() {
            const panel = document.getElementById('manual-mode-panel');
            if (operationMode === 'manual') {
                if (panel) panel.style.display = 'block';
                updateManualSignalIndicator();
            } else {
                if (panel) panel.style.display = 'none';
            }
        }

        function updateManualSignalIndicator() {
            const lastSignal = hft_state.last_signal || {};
            const signalType = lastSignal.type || 'hold';
            const confidence = lastSignal.confidence || 0;

            const flagEl = document.getElementById('manual-signal-flag');
            const confidenceEl = document.getElementById('manual-signal-confidence');
            const recommendationEl = document.getElementById('manual-recommendation');

            if (flagEl) {
                if (signalType === 'buy') {
                    flagEl.textContent = 'BUY';
                    flagEl.className = 'badge bg-success fs-4 p-3';
                } else if (signalType === 'sell') {
                    flagEl.textContent = 'SELL';
                    flagEl.className = 'badge bg-danger fs-4 p-3';
                } else {
                    flagEl.textContent = 'HOLD';
                    flagEl.className = 'badge bg-warning text-dark fs-4 p-3';
                }
            }

            if (confidenceEl) {
                confidenceEl.textContent = `${(confidence * 100).toFixed(1)}%`;
            }

            if (recommendationEl) {
                if (signalType === 'buy' && confidence > 0.6) {
                    recommendationEl.textContent = 'Consider buying - Strong buy signal detected';
                    recommendationEl.className = 'text-success';
                } else if (signalType === 'sell' && confidence > 0.6) {
                    recommendationEl.textContent = 'Consider selling - Strong sell signal detected';
                    recommendationEl.className = 'text-danger';
                } else if (confidence < 0.6) {
                    recommendationEl.textContent = 'Wait - Signal confidence too low';
                    recommendationEl.className = 'text-muted';
                } else {
                    recommendationEl.textContent = 'Hold current position';
                    recommendationEl.className = 'text-warning';
                }
            }
        }

        // Recording functions
        async function startRecording() {
            try {
                const response = await fetch('/api/hft/recording', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({action: 'start'})
                });
                const result = await response.json();
                if (result.recording) {
                    showTradeResult('success', 'Recording started');
                }
            } catch (error) {
                showTradeResult('danger', 'Failed to start recording');
            }
        }

        async function stopRecording() {
            try {
                const response = await fetch('/api/hft/recording', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({action: 'stop'})
                });
                const result = await response.json();
                if (!result.recording) {
                    showTradeResult('warning', 'Recording stopped');
                }
            } catch (error) {
                showTradeResult('danger', 'Failed to stop recording');
            }
        }

        async function generateReport() {
            const period = document.getElementById('report-period').value;
            try {
                const response = await fetch(`/api/hft/report?period=${period}`);
                const result = await response.json();
                if (result.report) {
                    showTradeResult('success', `Report generated for ${period}`);
                    // Display report in a modal or alert
                    alert(JSON.stringify(result.report, null, 2));
                }
            } catch (error) {
                showTradeResult('danger', 'Failed to generate report');
            }
        }

        async function syncWithMainBot() {
            try {
                await fetch('/api/hft/sync', {method: 'POST'});
                showTradeResult('success', 'Synced with main bot');
            } catch (error) {
                showTradeResult('danger', 'Failed to sync');
            }
        }

        async function resetHFTState() {
            if (confirm('Are you sure you want to reset HFT state?')) {
                try {
                    await fetch('/api/hft/reset', {method: 'POST'});
                    showTradeResult('success', 'HFT state reset');
                } catch (error) {
                    showTradeResult('danger', 'Failed to reset');
                }
            }
        }

        // Manual trading functions
        async function manualBuy() {
            const tradeSize = document.getElementById('trade-size').value;
            try {
                const response = await fetch('/api/hft/trade', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({side: 'buy', size_usd: parseFloat(tradeSize)})
                });
                const result = await response.json();
                showTradeResult('success', 'BUY executed: ' + result.message);
            } catch (error) {
                showTradeResult('danger', 'BUY failed: ' + error.message);
            }
        }

        async function manualSell() {
            const tradeSize = document.getElementById('trade-size').value;
            try {
                const response = await fetch('/api/hft/trade', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({side: 'sell', size_usd: parseFloat(tradeSize)})
                });
                const result = await response.json();
                showTradeResult('success', 'SELL executed: ' + result.message);
            } catch (error) {
                showTradeResult('danger', 'SELL failed: ' + error.message);
            }
        }

        function showTradeResult(type, message) {
            const resultEl = document.getElementById('trade-result');
            resultEl.className = 'badge fs-6 bg-' + type;
            resultEl.textContent = message;
            setTimeout(() => { resultEl.textContent = ''; }, 5000);
        }

        async function startHFT() {
            try {
                const response = await fetch('/api/hft/start', {method: 'POST'});
                const result = await response.json();
                if (result.is_running) {
                    showTradeResult('success', 'HFT Auto-Trading started');
                }
            } catch (error) {
                showTradeResult('danger', 'Failed to start HFT: ' + error.message);
            }
        }

        async function stopHFT() {
            try {
                const response = await fetch('/api/hft/stop', {method: 'POST'});
                const result = await response.json();
                if (!result.is_running) {
                    showTradeResult('warning', 'HFT Auto-Trading stopped');
                }
            } catch (error) {
                showTradeResult('danger', 'Failed to stop HFT: ' + error.message);
            }
        }

        function updateHFTUI(state) {
            // HFT Running Status
            const isRunning = state.is_running || false;
            const runningEl = document.getElementById('hft-running');
            runningEl.textContent = isRunning ? 'HFT Layer Active' : 'HFT Layer Stopped';
            runningEl.className = 'badge fs-5 ' + (isRunning ? 'status-running' : 'status-stopped');
            document.getElementById('hft-last-update').textContent =
                'Last update: ' + (state.last_update || 'never');

            // Update trading mode display
            const tradingMode = state.trading_mode || 'paper';
            const modeBadge = document.getElementById('trading-mode');
            if (modeBadge) {
                modeBadge.textContent = tradingMode.toUpperCase();
                modeBadge.className = 'badge fs-5 ' + (tradingMode === 'live' ? 'bg-danger' : 'bg-success');
            }

            // Update last sync time
            if (state.last_config_sync) {
                const syncEl = document.getElementById('last-config-sync');
                if (syncEl) {
                    syncEl.textContent = state.last_config_sync;
                }
            }

            // HMM Regime Badge
            const hmmState = state.hmm_state || 'neutral';
            const regimeBadge = document.getElementById('hmm-regime-badge');
            regimeBadge.textContent = hmmState.toUpperCase();
            regimeBadge.className = 'badge fs-4 p-3 ' +
                (hmmState === 'bullish' ? 'badge-hmm-bullish' :
                 hmmState === 'bearish' ? 'badge-hmm-bearish' : 'badge-hmm-neutral');

            // Signal Confidence
            const lastSignal = state.last_signal || {};
            const confidence = (lastSignal.confidence || 0) * 100;
            document.getElementById('confidence-value').textContent = confidence.toFixed(1) + '%';

            // Update confidence gauge chart
            updateConfidenceGauge(confidence);

            // Asset Delta
            document.getElementById('asset-delta').textContent =
                (state.asset_delta || 0).toFixed(8);

            // Total Trades
            document.getElementById('total-trades').textContent = state.total_trades || 0;

            // Current Price
            document.getElementById('current-price').textContent = '$' + (state.current_price || currentPrice).toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2});

            // Position
            document.getElementById('position-btc').textContent = (state.position_btc || 0).toFixed(8);

            // Latency Metrics
            const avgLatency = state.avg_latency_ms || 0;
            document.getElementById('avg-latency').textContent = avgLatency.toFixed(2);
            document.getElementById('avg-latency').className =
                'metric-value ' + (avgLatency < 50 ? 'latency-good' : avgLatency < 100 ? 'latency-warn' : 'latency-bad');

            // Recent Signals
            updateSignalTable(state);

            // Statistics
            const stats = state.statistics || {};
            document.getElementById('total-signals').textContent = stats.total_signals || 0;
            document.getElementById('buy-signals').textContent =
                (stats.signal_distribution?.buy || 0);
            document.getElementById('sell-signals').textContent =
                (stats.signal_distribution?.sell || 0);
            document.getElementById('hold-signals').textContent =
                (stats.signal_distribution?.hold || 0);
        }

        function updateConfidenceGauge(confidence) {
            const ctx = document.getElementById('confidence-gauge').getContext('2d');

            if (confidenceChart) {
                confidenceChart.destroy();
            }

            confidenceChart = new Chart(ctx, {
                type: 'doughnut',
                data: {
                    labels: ['Confidence', 'Uncertainty'],
                    datasets: [{
                        data: [confidence, 100 - confidence],
                        backgroundColor: [
                            confidence > 80 ? '#27ae60' :
                            confidence > 60 ? '#f39c12' : '#e74c3c',
                            '#ecf0f1'
                        ],
                        borderWidth: 0
                    }]
                },
                options: {
                    responsive: true,
                    cutout: '70%',
                    plugins: {
                        legend: { display: false }
                    }
                }
            });
        }

        function updateSignalTable(state) {
            const signalHistory = state.signal_history || [];
            const tableBody = document.getElementById('hft-signal-table');
            tableBody.innerHTML = '';

            signalHistory.slice(0, 10).forEach(signal => {
                const row = tableBody.insertRow();
                const signalClass = signal.type === 'buy' ? 'signal-buy' :
                                   signal.type === 'sell' ? 'signal-sell' : 'signal-hold';

                row.innerHTML = `
                    <td>${signal.timestamp || ''}</td>
                    <td class="${signalClass}">${signal.type || '-'}
                        ${signal.confidence ? `<small>(${(signal.confidence * 100).toFixed(1)}%)</small>` : ''}
                    </td>
                    <td>${(signal.confidence * 100).toFixed(1)}%</td>
                    <td>${(signal.expected_return * 100).toFixed(3)}%</td>
                    <td>${signal.latency_ms?.toFixed(2) || '0.00'}</td>
                    <td>${signal.reasoning || '-'}</td>
                `;
            });
        }

        // Initial load
        loadHFTState();
        loadMainBotStatus();

        // Auto-refresh every 2 seconds for HFT
        setInterval(loadHFTState, 2000);

        // Refresh main bot status every 5 seconds
        setInterval(loadMainBotStatus, 5000);
    </script>
</body>
</html>
'''


def get_config():
    """Get HFT configuration from environment."""
    return {
        'enabled': os.getenv('HFT_ENABLED', 'true').lower() == 'true',
        'websocket_provider': os.getenv('HFT_WEBSOCKET_PROVIDER', 'mock'),
        'probability_threshold': float(os.getenv('HFT_PROBABILITY_THRESHOLD', '0.65')),
        'exchange_fee_pct': float(os.getenv('HFT_EXCHANGE_FEE_PCT', '0.1')),
        'expected_gain_threshold_pct': float(os.getenv('HFT_EXPECTED_GAIN_THRESHOLD_PCT', '0.1')),
        'max_position_size_usd': float(os.getenv('HFT_MAX_POSITION_SIZE_USD', '5000'))
    }


def read_shared_state():
    """Read the shared bot state from the JSON file."""
    try:
        with open(STATE_FILE_PATH, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        return None


def write_shared_state(state):
    """Write to the shared bot state file."""
    try:
        with open(STATE_FILE_PATH, 'w') as f:
            json.dump(state, f, indent=2, default=str)
        return True
    except Exception as e:
        return False


def sync_hft_config_from_main():
    """Sync HFT configuration from the main bot's state file."""
    global hft_state

    state = read_shared_state()
    if state is None:
        return

    # Sync trading mode (paper/live)
    config = state.get('config', {})
    hft_state['trading_mode'] = config.get('mode', 'paper')

    # Sync HFT-specific config if present
    if 'hft_config' in state:
        hft_config = state['hft_config']
        if 'probability_threshold' in hft_config:
            if hft_processor:
                hft_processor.probability_threshold = hft_config['probability_threshold']
        if 'max_position_size_usd' in hft_config:
            if hft_executor:
                hft_executor.max_position_size_usd = hft_config['max_position_size_usd']
        if 'aggressiveness' in hft_config:
            from .hft_processor import AggressivenessLevel
            try:
                level = AggressivenessLevel(hft_config['aggressiveness'])
                if hft_processor:
                    hft_processor.set_aggressiveness(level)
                if hft_executor:
                    hft_executor.aggressiveness = level
                hft_state['aggressiveness'] = hft_config['aggressiveness']
            except ValueError:
                pass
        if 'operation_mode' in hft_config:
            hft_state['operation_mode'] = hft_config['operation_mode']

    # Sync market data (current price)
    market_data = state.get('market_data', {})
    if market_data.get('price'):
        hft_state['current_price'] = float(market_data['price'])

    # Sync portfolio state
    portfolio = state.get('portfolio', {})
    if portfolio.get('positions'):
        # Calculate position from portfolio
        for pos in portfolio['positions']:
            if pos.get('symbol') == 'BTC':
                hft_state['position_btc'] = float(pos.get('quantity', 0))

    # Sync recording status
    if 'trading_history' in state:
        hft_state['recording'] = state['trading_history'].get('enabled', False)
        hft_state['recording_duration_seconds'] = state['trading_history'].get('duration_seconds', 0)

    hft_state['last_config_sync'] = datetime.now().isoformat()


def initialize_hft_layer():
    """Initialize HFT layer components."""
    global websocket_manager, feature_engine, hft_processor, hft_executor

    config = get_config()

    # Initialize history recorder
    history_recorder = TradingHistoryRecorder()

    # Initialize Feature Engine
    feature_engine = FeatureEngine(
        log_return_window=10,
        volatility_window=30,
        price_pressure_window=20,
        hmm_state=HMMState.NEUTRAL
    )

    # Initialize HFT Processor
    hft_processor = HFTProcessor(
        probability_threshold=config['probability_threshold'],
        exchange_fee_pct=config['exchange_fee_pct'],
        expected_gain_threshold_pct=config['expected_gain_threshold_pct']
    )

    # Initialize HFT Executor with history recorder
    hft_executor = HFTEditor(
        max_position_size_usd=config['max_position_size_usd'],
        accumulation_enabled=True,
        history_recorder=history_recorder
    )

    # Initialize WebSocket Manager (mock for now)
    websocket_manager = WebSocketManager(
        symbol='BTCUSD',
        provider_type=config['websocket_provider'],
        base_price=50000.0,
        tick_interval_ms=100
    )

    # Register callbacks
    websocket_manager.on_tick(process_tick)
    websocket_manager.on_orderbook(process_orderbook)

    print("HFT Layer initialized successfully")


def process_tick(tick):
    """Process incoming tick data."""
    global hft_state

    start_time = time.time()

    # Sync config and HMM state from main bot on each tick (every 100ms)
    sync_hft_config_from_main()

    # Also sync HMM regime state from main bot predictions
    shared_state = read_shared_state()
    if shared_state:
        hmm_predictions = shared_state.get('hmm_predictions', {})
        current_regime = hmm_predictions.get('current_regime')
        if current_regime:
            # Map regime to HMMState
            from .hft_models import HMMState
            regime_map = {
                'bullish': HMMState.BULLISH,
                'bearish': HMMState.BEARISH,
                'neutral': HMMState.NEUTRAL
            }
            if current_regime in regime_map:
                hft_state['hmm_state'] = current_regime
                if feature_engine:
                    feature_engine.update_hmm_state(regime_map[current_regime])

    # Update feature engine
    feature_engine.on_tick(tick)

    # Generate features
    fv = feature_engine.get_feature_vector()

    # Run inference
    signal = hft_processor.infer(fv)

    # Calculate latency
    latency_ms = (time.time() - start_time) * 1000

    # Update state
    hft_state['last_signal'] = {
        'type': signal.signal_type.value,
        'confidence': signal.confidence,
        'expected_return': signal.expected_return,
        'latency_ms': signal.latency_ms,
        'reasoning': signal.reasoning,
        'timestamp': datetime.now().isoformat()
    }

    # Track latency
    hft_state['latency_samples'].append(latency_ms)
    if len(hft_state['latency_samples']) > 1000:
        hft_state['latency_samples'] = hft_state['latency_samples'][-1000:]

    # Update average latency
    hft_state['avg_latency_ms'] = sum(hft_state['latency_samples']) / len(hft_state['latency_samples'])

    # Update statistics
    hft_state['total_signals'] += 1
    signal_type = signal.signal_type.value
    hft_state['statistics']['signal_distribution'][signal_type] = \
        hft_state['statistics']['signal_distribution'].get(signal_type, 0) + 1

    # Add to signal history
    hft_state['signal_history'].insert(0, hft_state['last_signal'])
    if len(hft_state['signal_history']) > 100:
        hft_state['signal_history'] = hft_state['signal_history'][:100]

    # Execute signal if actionable
    if signal.is_actionable():
        order = hft_executor.execute_signal(signal, tick.price)
        if order:
            hft_state['total_trades'] += 1
            hft_state['asset_delta'] = hft_executor.get_position().net_delta
            hft_state['position_btc'] = hft_executor.get_position().total_btc


def process_orderbook(orderbook):
    """Process incoming order book data."""
    feature_engine.on_orderbook(orderbook)


def hft_background_loop():
    """Background loop for HFT processing."""
    config = get_config()

    if config['enabled']:
        print("Starting HFT background loop...")
        with websocket_manager:
            while hft_state['is_running']:
                time.sleep(0.1)  # Process every 100ms
    else:
        print("HFT layer disabled")


@app.route('/api/hft/health')
def health():
    """Health check endpoint."""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'version': '1.0.0'
    })


@app.route('/api/hft/state')
def get_state():
    """Get current HFT state."""
    # Sync with main bot config before returning state
    sync_hft_config_from_main()
    return jsonify(hft_state)


@app.route('/api/hft/config', methods=['GET'])
def get_config_endpoint():
    """Get HFT configuration."""
    config = get_config()
    config['aggressiveness'] = hft_processor.aggressiveness.value if hft_processor else 'moderate'
    config['operation_mode'] = hft_state.get('operation_mode', 'bot')
    config['recording'] = hft_state.get('recording', False)
    return jsonify(config)


@app.route('/api/hft/config', methods=['POST'])
def update_hft_config():
    """Update HFT configuration."""
    global hft_state

    data = request.get_json()

    # Update aggressiveness
    if 'aggressiveness' in data:
        from .hft_processor import AggressivenessLevel
        try:
            level = AggressivenessLevel(data['aggressiveness'])
            if hft_processor:
                hft_processor.set_aggressiveness(level)
            if hft_executor:
                hft_executor.aggressiveness = level
            hft_state['aggressiveness'] = data['aggressiveness']
        except ValueError:
            pass

    # Update operation mode
    if 'operation_mode' in data:
        hft_state['operation_mode'] = data['operation_mode']

    return jsonify({'status': 'ok', 'config': get_config()})


@app.route('/api/hft/recording', methods=['POST'])
def control_recording():
    """Start/stop trading history recording."""
    global hft_state

    data = request.get_json()
    action = data.get('action', 'start')

    if action == 'start':
        if hft_executor and hft_executor.history_recorder:
            hft_executor.history_recorder.start_recording()
            hft_state['recording'] = True
            return jsonify({'status': 'ok', 'recording': True})
    elif action == 'stop':
        if hft_executor and hft_executor.history_recorder:
            hft_executor.history_recorder.stop_recording()
            hft_state['recording'] = False
            return jsonify({'status': 'ok', 'recording': False})

    return jsonify({'status': 'error', 'message': 'Recording control failed'}), 400


@app.route('/api/hft/report')
def generate_hft_report():
    """Generate trading report."""
    from .history import ReportGenerator, ReportPeriod

    period_str = request.args.get('period', '6h')

    # Map period string to ReportPeriod enum
    period_map = {
        '1h': ReportPeriod.HOUR,
        '3h': ReportPeriod.THREE_HOURS,
        '6h': ReportPeriod.SIX_HOURS,
        '12h': ReportPeriod.TWELVE_HOURS,
        '18h': ReportPeriod.EIGHTEEN_HOURS,
        '24h': ReportPeriod.TWENTY_FOUR_HOURS,
        'day': ReportPeriod.DAY,
        'week': ReportPeriod.WEEK
    }

    period = period_map.get(period_str, ReportPeriod.SIX_HOURS)

    if hft_executor and hft_executor.history_recorder:
        generator = ReportGenerator(hft_executor.history_recorder)
        report = generator.generate_report(period)

        return jsonify({
            'status': 'ok',
            'report': report.to_dict()
        })

    return jsonify({'status': 'error', 'message': 'Recording not available'}), 400


@app.route('/api/hft/analytics')
def get_hft_analytics():
    """Get analytics and optimization suggestions."""
    from .history import AnalyticsEngine

    if hft_executor and hft_executor.history_recorder:
        engine = AnalyticsEngine(hft_executor.history_recorder)
        suggestions = engine.generate_optimization_suggestions()

        return jsonify({
            'status': 'ok',
            'suggestions': [s.to_dict() for s in suggestions]
        })

    return jsonify({'status': 'error', 'message': 'Analytics not available'}), 400


@app.route('/api/hft/start', methods=['POST'])
def start_hft():
    """Start HFT layer."""
    global hft_state

    if not hft_state['is_running']:
        hft_state['is_running'] = True
        Thread(target=hft_background_loop, daemon=True).start()

    return jsonify({'status': 'ok', 'is_running': True})


@app.route('/api/hft/stop', methods=['POST'])
def stop_hft():
    """Stop HFT layer."""
    global hft_state

    hft_state['is_running'] = False

    return jsonify({'status': 'ok', 'is_running': False})


@app.route('/api/hft/reset', methods=['POST'])
def reset_hft():
    """Reset HFT layer state."""
    global hft_state

    hft_state = {
        'is_running': False,
        'hmm_state': 'neutral',
        'last_signal': None,
        'asset_delta': 0.0,
        'avg_latency_ms': 0.0,
        'total_signals': 0,
        'total_trades': 0,
        'signal_history': [],
        'latency_samples': [],
        'statistics': {
            'total_signals': 0,
            'signal_distribution': {
                'buy': 0,
                'hold': 0,
                'sell': 0
            }
        }
    }

    if hft_executor:
        hft_executor.reset()

    return jsonify({'status': 'ok'})


@app.route('/api/hft/trade', methods=['POST'])
def manual_trade():
    """Execute manual buy/sell trade."""
    global hft_state

    data = request.get_json()
    side = data.get('side', 'buy')
    size_usd = float(data.get('size_usd', 1000))

    if not hft_executor:
        return jsonify({'status': 'error', 'message': 'HFT executor not initialized'}), 500

    # Get current price from shared state or default
    shared_state = read_shared_state()
    current_price = 50000.0
    if shared_state and shared_state.get('market_data', {}).get('price'):
        current_price = float(shared_state['market_data']['price'])

    # Check trading mode from shared state
    trading_mode = 'paper'
    if shared_state and shared_state.get('config', {}).get('mode'):
        trading_mode = shared_state['config']['mode']

    # Create a manual signal for execution
    from .hft_models import HFTSignal, SignalType

    signal_type = SignalType.BUY if side == 'buy' else SignalType.SELL
    signal = HFTSignal(
        timestamp=datetime.now(),
        signal_type=signal_type,
        confidence=1.0,  # Manual trade has 100% confidence
        expected_return=0.0
    )

    # Execute the trade
    order = hft_executor.execute_signal(signal, current_price)

    if order:
        position = hft_executor.get_position()
        total_value_usd = position.base_asset_held * current_price + position.quote_asset_held

        with hft_state_lock:
            hft_state['total_trades'] += 1
            hft_state['asset_delta'] = position.net_delta
            hft_state['position_btc'] = position.total_btc
            hft_state['current_price'] = current_price

        # Update shared state with new portfolio info
        if shared_state:
            portfolio = shared_state.get('portfolio', {})
            portfolio['total_value_usd'] = total_value_usd
            portfolio['buying_power'] = position.cash_usd
            portfolio['unrealized_pnl'] = position.unrealized_pnl
            portfolio['realized_pnl'] = position.realized_pnl
            portfolio['positions'] = [{'symbol': 'BTC', 'quantity': position.total_btc}]
            portfolio['timestamp'] = datetime.now().isoformat()
            shared_state['portfolio'] = portfolio
            write_shared_state(shared_state)

        return jsonify({
            'status': 'ok',
            'message': f'{side.upper()} {order.amount:.8f} @ ${current_price:.2f}',
            'order': {
                'side': order.side,
                'amount': order.amount,
                'price': order.price
            },
            'position': {
                'btc': position.total_btc,
                'value_usd': total_value_usd,
                'cash_usd': position.cash_usd,
                'unrealized_pnl': position.unrealized_pnl,
                'realized_pnl': position.realized_pnl
            },
            'trading_mode': trading_mode
        })
    else:
        return jsonify({'status': 'error', 'message': 'Trade execution failed'}), 400


@app.route('/')
def index():
    """Root endpoint - serve HFT dashboard."""
    return Response(HFT_DASHBOARD_HTML, mimetype='text/html')


@app.route('/hft')
def hft_dashboard():
    """HFT dashboard endpoint."""
    return Response(HFT_DASHBOARD_HTML, mimetype='text/html')


def run_server():
    """Run the HFT layer Flask server."""
    global hft_state

    initialize_hft_layer()

    # Auto-start HFT layer
    hft_state['is_running'] = True
    Thread(target=hft_background_loop, daemon=True).start()
    print("HFT Layer started automatically")

    app.run(host='0.0.0.0', port=5001, debug=False)


if __name__ == '__main__':
    run_server()
