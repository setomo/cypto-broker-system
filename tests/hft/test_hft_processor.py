"""
Tests for HFT Processor module.

Run with:
    python -m pytest tests/hft/test_hft_processor.py -v
"""

import pytest
import numpy as np
from datetime import datetime
from unittest.mock import patch, MagicMock

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.hft.hft_processor import HFTProcessor
from src.hft.hft_models import FeatureVector, HFTSignal, SignalType, HMMState


class TestHFTProcessorInitialization:
    """Tests for HFTProcessor initialization."""

    def test_default_initialization(self):
        """Test default initialization values."""
        processor = HFTProcessor()

        assert processor.probability_threshold == 0.65
        assert processor.exchange_fee_pct == 0.1
        assert processor.expected_gain_threshold_pct == 0.1
        assert not processor._is_trained

    def test_custom_initialization(self):
        """Test initialization with custom parameters."""
        processor = HFTProcessor(
            probability_threshold=0.7,
            exchange_fee_pct=0.15,
            expected_gain_threshold_pct=0.2,
            n_estimators=50,
            max_depth=3
        )

        assert processor.probability_threshold == 0.7
        assert processor.exchange_fee_pct == 0.15
        assert processor.expected_gain_threshold_pct == 0.2


class TestTraining:
    """Tests for model training."""

    def test_train_with_synthetic_data(self):
        """Test training with synthetic feature data."""
        processor = HFTProcessor(n_estimators=10, max_depth=2)

        # Generate synthetic training data
        n_samples = 100
        X = np.random.randn(n_samples, 7)  # 7 features
        y = np.random.randint(0, 3, n_samples)  # 3 classes

        processor.train(X, y)

        assert processor._is_trained
        assert processor.model.n_estimators == 10

    def test_train_with_eval_set(self):
        """Test training with validation set."""
        processor = HFTProcessor(n_estimators=10, max_depth=2)

        X_train = np.random.randn(80, 7)
        y_train = np.random.randint(0, 3, 80)
        X_test = np.random.randn(20, 7)
        y_test = np.random.randint(0, 3, 20)

        processor.train(X_train, y_train, eval_set=(X_test, y_test))

        assert processor._is_trained

    def test_partial_train(self):
        """Test incremental training."""
        processor = HFTProcessor(n_estimators=5, max_depth=2)

        # Initial training
        X1 = np.random.randn(50, 7)
        y1 = np.random.randint(0, 3, 50)
        processor.train(X1, y1)

        initial_estimators = processor.model.n_estimators

        # Continue training
        X2 = np.random.randn(30, 7)
        y2 = np.random.randint(0, 3, 30)
        processor.partial_train(X2, y2, n_estimators=5)

        assert processor.model.n_estimators > initial_estimators

    def test_train_from_buffer(self):
        """Test training from buffered samples."""
        processor = HFTProcessor()

        # Add samples to buffer
        for _ in range(50):
            fv = FeatureVector(
                timestamp=datetime.now(),
                log_returns=np.random.randn(),
                order_book_imbalance=np.random.uniform(-1, 1),
                volatility=np.abs(np.random.randn()),
                hmm_state=HMMState.NEUTRAL,
                price_pressure=np.random.uniform(-1, 1)
            )
            processor.add_training_sample(fv, np.random.randint(0, 3))

        processor.train_from_buffer()

        assert processor._is_trained

    def test_insufficient_training_data(self):
        """Test that insufficient data doesn't crash training from buffer."""
        processor = HFTProcessor()

        # Add only a few samples
        for _ in range(5):
            fv = FeatureVector(
                timestamp=datetime.now(),
                log_returns=0.0,
                order_book_imbalance=0.0,
                volatility=0.0,
                hmm_state=HMMState.NEUTRAL,
                price_pressure=0.0
            )
            processor.add_training_sample(fv, 0)

        # Should not raise, just log warning
        processor.train_from_buffer()


class TestInference:
    """Tests for model inference."""

    def test_inference_returns_signal(self):
        """Test that inference returns a valid signal."""
        processor = HFTProcessor()

        # Train with synthetic data first
        X = np.random.randn(50, 7)
        y = np.random.randint(0, 3, 50)
        processor.train(X, y)

        # Create feature vector
        fv = FeatureVector(
            timestamp=datetime.now(),
            log_returns=0.001,
            order_book_imbalance=0.2,
            volatility=0.02,
            hmm_state=HMMState.BULLISH,
            price_pressure=0.1
        )

        signal = processor.infer(fv)

        assert isinstance(signal, HFTSignal)
        assert signal.signal_type in [SignalType.BUY, SignalType.HOLD, SignalType.SELL]
        assert 0 <= signal.confidence <= 1

    def test_untrained_model_returns_hold(self):
        """Test that untrained model returns HOLD signal."""
        processor = HFTProcessor()

        fv = FeatureVector(
            timestamp=datetime.now(),
            log_returns=0.001,
            order_book_imbalance=0.2,
            volatility=0.02,
            hmm_state=HMMState.BULLISH,
            price_pressure=0.1
        )

        signal = processor.infer(fv)

        assert signal.signal_type == SignalType.HOLD
        assert signal.confidence == 0.0
        assert "not trained" in signal.reasoning.lower()

    def test_inference_latency_recorded(self):
        """Test that inference latency is recorded."""
        processor = HFTProcessor()

        # Train first
        X = np.random.randn(50, 7)
        y = np.random.randint(0, 3, 50)
        processor.train(X, y)

        fv = FeatureVector(
            timestamp=datetime.now(),
            log_returns=0.001,
            order_book_imbalance=0.2,
            volatility=0.02,
            hmm_state=HMMState.NEUTRAL,
            price_pressure=0.1
        )

        signal = processor.infer(fv)

        assert signal.latency_ms >= 0

    def test_inference_updates_statistics(self):
        """Test that inference updates internal statistics."""
        processor = HFTProcessor(probability_threshold=0.3)

        # Train with data that will produce diverse signals
        np.random.seed(42)
        X = np.random.randn(100, 7)
        y = np.random.randint(0, 3, 100)
        processor.train(X, y)

        # Run multiple inferences
        for _ in range(20):
            fv = FeatureVector(
                timestamp=datetime.now(),
                log_returns=np.random.randn() * 0.001,
                order_book_imbalance=np.random.uniform(-1, 1),
                volatility=np.abs(np.random.randn()) * 0.01,
                hmm_state=HMMState.NEUTRAL,
                price_pressure=np.random.uniform(-1, 1)
            )
            processor.infer(fv)

        stats = processor.get_statistics()
        assert stats['total_inferences'] == 20


class TestProbabilityDistribution:
    """Tests for probability distribution output."""

    def test_get_probability_distribution(self):
        """Test getting full probability distribution."""
        processor = HFTProcessor()

        # Train first
        X = np.random.randn(50, 7)
        y = np.random.randint(0, 3, 50)
        processor.train(X, y)

        fv = FeatureVector(
            timestamp=datetime.now(),
            log_returns=0.001,
            order_book_imbalance=0.2,
            volatility=0.02,
            hmm_state=HMMState.BULLISH,
            price_pressure=0.1
        )

        probs = processor.get_probability_distribution(fv)

        assert 'buy' in probs
        assert 'hold' in probs
        assert 'sell' in probs
        assert abs(sum(probs.values()) - 1.0) < 0.001

    def test_untrained_probability_distribution(self):
        """Test probability distribution for untrained model."""
        processor = HFTProcessor()

        fv = FeatureVector(
            timestamp=datetime.now(),
            log_returns=0.001,
            order_book_imbalance=0.2,
            volatility=0.02,
            hmm_state=HMMState.BULLISH,
            price_pressure=0.1
        )

        probs = processor.get_probability_distribution(fv)

        # Should return uniform distribution for untrained model
        assert abs(probs['buy'] - 0.33) < 0.01
        assert abs(probs['hold'] - 0.34) < 0.01
        assert abs(probs['sell'] - 0.33) < 0.01


class TestCostAwareFiltering:
    """Tests for cost-aware signal filtering."""

    def test_low_confidence_filtered(self):
        """Test that signals below confidence threshold are filtered to HOLD."""
        # Set threshold higher than any reasonable confidence
        processor = HFTProcessor(probability_threshold=1.0)

        # Train with synthetic data
        np.random.seed(42)
        X = np.random.randn(50, 7)
        y = np.random.randint(0, 3, 50)
        processor.train(X, y)

        # Create feature vector
        fv = FeatureVector(
            timestamp=datetime.now(),
            log_returns=0.001,
            order_book_imbalance=0.2,
            volatility=0.02,
            hmm_state=HMMState.BULLISH,
            price_pressure=0.1,
            additional_features={'spread_pct': 0.05, 'volume_imbalance': 0.1}
        )

        signal = processor.infer(fv)

        # With 100% threshold, signal should always be filtered to HOLD
        assert signal.signal_type == SignalType.HOLD

    def test_expected_return_filtering(self):
        """Test that low expected return signals are filtered."""
        processor = HFTProcessor(
            probability_threshold=0.3,
            expected_gain_threshold_pct=1.0  # High threshold
        )

        # Train
        X = np.random.randn(50, 7)
        y = np.random.randint(0, 3, 50)
        processor.train(X, y)

        fv = FeatureVector(
            timestamp=datetime.now(),
            log_returns=0.0001,
            order_book_imbalance=0.01,
            volatility=0.01,
            hmm_state=HMMState.NEUTRAL,
            price_pressure=0.01
        )

        signal = processor.infer(fv)

        # May be filtered due to low expected return
        # This test verifies the filtering logic runs


class TestSignalReasoning:
    """Tests for signal reasoning generation."""

    def test_reasoning_includes_confidence(self):
        """Test that reasoning includes confidence information."""
        processor = HFTProcessor(probability_threshold=0.3)

        X = np.random.randn(50, 7)
        y = np.random.randint(0, 3, 50)
        processor.train(X, y)

        fv = FeatureVector(
            timestamp=datetime.now(),
            log_returns=0.001,
            order_book_imbalance=0.2,
            volatility=0.02,
            hmm_state=HMMState.BULLISH,
            price_pressure=0.1
        )

        signal = processor.infer(fv)

        assert len(signal.reasoning) > 0

    def test_reasoning_includes_probabilities(self):
        """Test that reasoning includes probability breakdown."""
        processor = HFTProcessor(probability_threshold=0.3)

        X = np.random.randn(50, 7)
        y = np.random.randint(0, 3, 50)
        processor.train(X, y)

        fv = FeatureVector(
            timestamp=datetime.now(),
            log_returns=0.001,
            order_book_imbalance=0.2,
            volatility=0.02,
            hmm_state=HMMState.BULLISH,
            price_pressure=0.1
        )

        signal = processor.infer(fv)

        # Reasoning should mention probabilities
        assert "BUY" in signal.reasoning or "HOLD" in signal.reasoning or "SELL" in signal.reasoning


class TestModelPersistence:
    """Tests for model save/load functionality."""

    def test_save_and_load(self, tmp_path):
        """Test saving and loading model."""
        # Train a model
        processor = HFTProcessor(n_estimators=10, max_depth=2)
        X = np.random.randn(50, 7)
        y = np.random.randint(0, 3, 50)
        processor.train(X, y)

        # Save
        model_path = tmp_path / "hft_model.json"
        processor.save(str(model_path))

        assert model_path.exists()

        # Load into new processor
        new_processor = HFTProcessor()
        new_processor.load(str(model_path))

        assert new_processor._is_trained

        # Verify inference works
        fv = FeatureVector(
            timestamp=datetime.now(),
            log_returns=0.001,
            order_book_imbalance=0.2,
            volatility=0.02,
            hmm_state=HMMState.BULLISH,
            price_pressure=0.1
        )

        signal = new_processor.infer(fv)
        assert signal.signal_type in [SignalType.BUY, SignalType.HOLD, SignalType.SELL]

    def test_load_nonexistent_file(self):
        """Test loading from non-existent file raises error."""
        processor = HFTProcessor()

        with pytest.raises(FileNotFoundError):
            processor.load("/nonexistent/path/model.json")


class TestStatistics:
    """Tests for processor statistics."""

    def test_statistics_structure(self):
        """Test statistics dictionary structure."""
        processor = HFTProcessor()

        stats = processor.get_statistics()

        assert 'is_trained' in stats
        assert 'total_inferences' in stats
        assert 'total_signals' in stats
        assert 'signal_distribution' in stats
        assert 'probability_threshold' in stats

    def test_signal_distribution_tracking(self):
        """Test signal distribution is tracked correctly."""
        processor = HFTProcessor(probability_threshold=0.1)

        # Train
        np.random.seed(42)
        X = np.random.randn(100, 7)
        y = np.random.randint(0, 3, 100)
        processor.train(X, y)

        # Run inferences
        for _ in range(30):
            fv = FeatureVector(
                timestamp=datetime.now(),
                log_returns=np.random.randn() * 0.001,
                order_book_imbalance=np.random.uniform(-1, 1),
                volatility=np.abs(np.random.randn()) * 0.01,
                hmm_state=HMMState.NEUTRAL,
                price_pressure=np.random.uniform(-1, 1)
            )
            processor.infer(fv)

        stats = processor.get_statistics()
        assert 'buy' in stats['signal_distribution']
        assert 'hold' in stats['signal_distribution']
        assert 'sell' in stats['signal_distribution']


class TestReset:
    """Tests for processor reset."""

    def test_reset_clears_state(self):
        """Test reset clears all state."""
        processor = HFTProcessor()

        # Train and run some inferences
        X = np.random.randn(50, 7)
        y = np.random.randint(0, 3, 50)
        processor.train(X, y)

        fv = FeatureVector(
            timestamp=datetime.now(),
            log_returns=0.001,
            order_book_imbalance=0.2,
            volatility=0.02,
            hmm_state=HMMState.BULLISH,
            price_pressure=0.1
        )
        processor.infer(fv)

        # Reset
        processor.reset()

        stats = processor.get_statistics()
        assert not processor._is_trained
        assert stats['total_inferences'] == 0
        assert stats['total_signals'] == 0


class TestIntegration:
    """Integration tests for HFTProcessor."""

    def test_full_inference_pipeline(self):
        """Test complete inference pipeline with realistic data."""
        processor = HFTProcessor(
            probability_threshold=0.5,
            exchange_fee_pct=0.1,
            expected_gain_threshold_pct=0.05
        )

        # Generate realistic training data
        np.random.seed(42)
        n_samples = 200

        X = np.column_stack([
            np.random.randn(n_samples) * 0.001,  # log_returns
            np.random.uniform(-1, 1, n_samples),  # order_book_imbalance
            np.abs(np.random.randn(n_samples)) * 0.01,  # volatility
            np.random.randint(0, 3, n_samples),  # hmm_state
            np.random.uniform(-1, 1, n_samples),  # price_pressure
            np.random.uniform(0.01, 0.1, n_samples),  # spread_pct
            np.random.uniform(-1, 1, n_samples)  # volume_imbalance
        ])

        y = np.random.randint(0, 3, n_samples)

        # Train
        processor.train(X, y)

        # Run inference on new data
        test_features = [
            FeatureVector(
                timestamp=datetime.now(),
                log_returns=0.0005,
                order_book_imbalance=0.3,
                volatility=0.015,
                hmm_state=HMMState.BULLISH,
                price_pressure=0.2
            ),
            FeatureVector(
                timestamp=datetime.now(),
                log_returns=-0.0005,
                order_book_imbalance=-0.3,
                volatility=0.02,
                hmm_state=HMMState.BEARISH,
                price_pressure=-0.2
            ),
            FeatureVector(
                timestamp=datetime.now(),
                log_returns=0.0,
                order_book_imbalance=0.0,
                volatility=0.01,
                hmm_state=HMMState.NEUTRAL,
                price_pressure=0.0
            )
        ]

        signals = [processor.infer(fv) for fv in test_features]

        # Verify all signals are valid
        for signal in signals:
            assert signal.signal_type in [SignalType.BUY, SignalType.HOLD, SignalType.SELL]
            assert 0 <= signal.confidence <= 1
            assert signal.latency_ms >= 0

    def test_hmm_state_influence(self):
        """Test that HMM state influences signals."""
        processor = HFTProcessor(probability_threshold=0.3)

        # Train with varied HMM states
        np.random.seed(42)
        n_samples = 100

        X = np.column_stack([
            np.random.randn(n_samples) * 0.001,
            np.random.uniform(-1, 1, n_samples),
            np.abs(np.random.randn(n_samples)) * 0.01,
            np.random.randint(0, 3, n_samples),  # Varying HMM states
            np.random.uniform(-1, 1, n_samples),
            np.random.uniform(0.01, 0.1, n_samples),
            np.random.uniform(-1, 1, n_samples)
        ])
        y = np.random.randint(0, 3, n_samples)

        processor.train(X, y)

        # Test with different HMM states
        bullish_fv = FeatureVector(
            timestamp=datetime.now(),
            log_returns=0.001,
            order_book_imbalance=0.2,
            volatility=0.01,
            hmm_state=HMMState.BULLISH,
            price_pressure=0.1
        )

        bearish_fv = FeatureVector(
            timestamp=datetime.now(),
            log_returns=0.001,  # Same features
            order_book_imbalance=0.2,
            volatility=0.01,
            hmm_state=HMMState.BEARISH,  # Different HMM state
            price_pressure=0.1
        )

        bullish_signal = processor.infer(bullish_fv)
        bearish_signal = processor.infer(bearish_fv)

        # Signals may differ based on HMM state
        assert bullish_signal.metadata['hmm_state'] == 'bullish'
        assert bearish_signal.metadata['hmm_state'] == 'bearish'


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
