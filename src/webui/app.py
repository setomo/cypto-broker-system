"""Flask web UI for the trading bot."""

from flask import Flask, render_template, jsonify, request
from src.utils.state_manager import get_state_manager
from datetime import datetime

app = Flask(__name__)
state_manager = get_state_manager()


@app.route('/')
def index():
    """Main dashboard page."""
    return render_template('index.html')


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


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
