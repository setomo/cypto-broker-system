"""Flask web UI for the trading bot."""

from flask import Flask, render_template, jsonify, request
from src.utils.state_manager import get_state_manager
from datetime import datetime
import os

app = Flask(__name__)
state_manager = get_state_manager()

# Path to shared state file (relative to this file)
STATE_FILE_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data', 'bot_state.json')


@app.route('/')
def index():
    """Main dashboard page."""
    return render_template('index.html')


@app.route('/hft')
def hft_dashboard():
    """HFT Workload dashboard page."""
    return render_template('hft_dashboard.html')


@app.route('/api/state')
def get_state():
    """Get complete bot state as JSON."""
    return jsonify(state_manager.get_state())


@app.route('/api/market_data')
def get_market_data():
    """Get latest market data."""
    return jsonify(state_manager.get_section('market_data'))


@app.route('/api/hmm_predictions')
def get_hmm_predictions():
    """Get HMM predictions."""
    return jsonify(state_manager.get_section('hmm_predictions'))


@app.route('/api/signals')
def get_signals():
    """Get trading signals."""
    return jsonify(state_manager.get_section('signals'))


@app.route('/api/portfolio')
def get_portfolio():
    """Get portfolio state."""
    return jsonify(state_manager.get_section('portfolio'))


@app.route('/api/config', methods=['GET', 'POST'])
def update_config():
    """Get or update configuration."""
    if request.method == 'POST':
        config = request.get_json()
        state_manager.update_config(config)
        return jsonify({'status': 'ok'})
    return jsonify(state_manager.get_section('config'))


@app.route('/api/bot_status')
def get_bot_status():
    """Get bot status."""
    return jsonify(state_manager.get_section('bot_status'))


# HFT API Endpoints

@app.route('/api/hft/state')
def get_hft_state():
    """Get current HFT processor state."""
    # This would be populated by the HFT layer in production
    return jsonify({
        'is_running': False,
        'hmm_state': 'neutral',
        'last_signal': None,
        'asset_delta': 0.0,
        'avg_latency_ms': 0.0,
        'total_signals': 0,
        'total_trades': 0,
        'signal_history': [],
        'statistics': {
            'total_signals': 0,
            'signal_distribution': {
                'buy': 0,
                'hold': 0,
                'sell': 0
            }
        }
    })


@app.route('/api/hft/signal_history')
def get_hft_signal_history():
    """Get recent HFT signals."""
    # This would be populated by the HFT layer in production
    return jsonify([])


@app.route('/api/hft/config', methods=['GET', 'POST'])
def update_hft_config():
    """Get or update HFT configuration in the shared state file."""
    import json

    # Read current state
    try:
        with open(STATE_FILE_PATH, 'r') as f:
            state = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        state = {'hft_config': {}}

    if request.method == 'POST':
        config = request.get_json()
        if 'hft_config' not in state:
            state['hft_config'] = {}
        state['hft_config'].update(config)

        # Write back to state file
        with open(STATE_FILE_PATH, 'w') as f:
            json.dump(state, f, indent=2, default=str)

        return jsonify({'status': 'ok'})

    return jsonify(state.get('hft_config', {
        'enabled': False,
        'probability_threshold': 0.65,
        'exchange_fee_pct': 0.1,
        'expected_gain_threshold_pct': 0.1,
        'max_position_size_usd': 5000.0,
        'accumulation_enabled': True
    }))


@app.route('/api/hft/sync', methods=['POST'])
def sync_hft_state():
    """Trigger HFT layer to sync with main bot state."""
    # This endpoint can be called to force a sync
    # The HFT layer reads from the shared state file directly
    return jsonify({'status': 'ok', 'message': 'Sync triggered'})


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
