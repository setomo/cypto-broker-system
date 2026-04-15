"""
Mock WebSocket benchmark script for HFT layer testing.

Simulates high-frequency data streams and measures end-to-end latency
from data receipt to model inference.

Usage:
    python -m src.hft.mock_websocket --duration 60 --target-latency 100
    python -m src.hft.mock_websocket --duration 30 --interval 10
"""

import argparse
import time
import statistics
from datetime import datetime
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

from .websocket_manager import WebSocketManager
from .feature_engine import FeatureEngine
from .hft_processor import HFTProcessor
from .hft_models import TickData, OrderBookData, HMMState


@dataclass
class LatencyRecord:
    """Record of a single latency measurement."""
    timestamp: datetime
    receipt_time: float  # Time when data received (seconds since epoch)
    processing_start: float  # Time when processing started
    processing_end: float  # Time when inference completed
    latency_ms: float
    signal_type: str
    confidence: float


class LatencyMonitor:
    """Monitors and records latency metrics."""

    def __init__(self):
        self.records: List[LatencyRecord] = []
        self._start_time: Optional[float] = None

    def start(self) -> None:
        """Start monitoring."""
        self._start_time = time.time()
        self.records.clear()

    def record(self, latency_ms: float, signal_type: str, confidence: float) -> None:
        """Record a latency measurement."""
        self.records.append(LatencyRecord(
            timestamp=datetime.now(),
            receipt_time=time.time(),
            processing_start=time.time(),
            processing_end=time.time(),
            latency_ms=latency_ms,
            signal_type=signal_type,
            confidence=confidence
        ))

    def get_statistics(self) -> Dict[str, Any]:
        """Get latency statistics."""
        if not self.records:
            return {
                'count': 0,
                'avg_ms': 0,
                'min_ms': 0,
                'max_ms': 0,
                'p50_ms': 0,
                'p95_ms': 0,
                'p99_ms': 0
            }

        latencies = [r.latency_ms for r in self.records]
        latencies_sorted = sorted(latencies)

        return {
            'count': len(latencies),
            'avg_ms': statistics.mean(latencies),
            'min_ms': min(latencies),
            'max_ms': max(latencies),
            'p50_ms': statistics.median(latencies),
            'p95_ms': latencies_sorted[int(len(latencies) * 0.95)] if len(latencies) > 20 else max(latencies),
            'p99_ms': latencies_sorted[int(len(latencies) * 0.99)] if len(latencies) > 100 else max(latencies)
        }


def run_benchmark(
    duration_seconds: int = 60,
    tick_interval_ms: int = 10,
    target_latency_ms: float = 100.0,
    base_price: float = 50000.0
) -> Dict[str, Any]:
    """
    Run HFT latency benchmark.

    Args:
        duration_seconds: How long to run the benchmark
        tick_interval_ms: Interval between simulated ticks
        target_latency_ms: Target maximum latency
        base_price: Base price for mock data

    Returns:
        Dictionary with benchmark results
    """
    print("=" * 60)
    print("HFT Layer Latency Benchmark")
    print("=" * 60)
    print(f"Duration: {duration_seconds} seconds")
    print(f"Tick interval: {tick_interval_ms} ms")
    print(f"Target latency: {target_latency_ms} ms")
    print("=" * 60)

    # Initialize components
    print("\n[1/4] Initializing components...")
    websocket = WebSocketManager(
        symbol="BTCUSD",
        provider_type="mock",
        base_price=base_price,
        tick_interval_ms=tick_interval_ms
    )

    feature_engine = FeatureEngine(
        log_return_window=10,
        volatility_window=30,
        price_pressure_window=20,
        hmm_state=HMMState.NEUTRAL
    )

    processor = HFTProcessor(
        probability_threshold=0.65,
        exchange_fee_pct=0.1,
        expected_gain_threshold_pct=0.1,
        n_estimators=50,
        max_depth=4
    )

    # Train the processor with synthetic data
    print("[2/4] Training HFT processor...")
    import numpy as np
    np.random.seed(42)
    X_train = np.random.randn(200, 7)
    y_train = np.random.randint(0, 3, 200)
    processor.train(X_train, y_train)
    print("  Training complete.")

    # Set up monitoring
    monitor = LatencyMonitor()
    monitor.start()

    # Track metrics
    tick_count = [0]
    inference_count = [0]
    start_time = [time.time()]

    def on_tick(tick):
        """Process tick and measure latency."""
        tick_count[0] += 1
        receipt_time = time.time()

        # Process through feature engine
        feature_engine.on_tick(tick)

        # Generate features
        fv = feature_engine.get_feature_vector()

        # Run inference and measure time
        inference_start = time.time()
        signal = processor.infer(fv)
        inference_end = time.time()

        latency_ms = (inference_end - receipt_time) * 1000
        inference_count[0] += 1

        monitor.record(
            latency_ms=latency_ms,
            signal_type=signal.signal_type.value,
            confidence=signal.confidence
        )

        # Progress indicator every 100 ticks
        if tick_count[0] % 100 == 0:
            stats = monitor.get_statistics()
            print(f"\r  Processed {tick_count[0]} ticks - Avg latency: {stats['avg_ms']:.2f} ms", end="", flush=True)

    def on_orderbook(ob):
        """Process order book updates."""
        feature_engine.on_orderbook(ob)

    # Register callbacks
    websocket.on_tick(on_tick)
    websocket.on_orderbook(on_orderbook)

    # Run benchmark
    print("\n[3/4] Running benchmark...")
    print("  Processing ticks...")

    websocket.connect()

    try:
        elapsed = 0
        while elapsed < duration_seconds:
            time.sleep(1)
            elapsed = time.time() - start_time[0]

            # Progress update every second
            remaining = duration_seconds - elapsed
            if remaining > 0:
                stats = monitor.get_statistics()
                print(f"\r  Progress: {elapsed:.1f}s / {duration_seconds}s | "
                      f"Ticks: {tick_count[0]} | "
                      f"Avg latency: {stats['avg_ms']:.2f} ms | "
                      f"Max latency: {stats['max_ms']:.2f} ms", end="", flush=True)
    except KeyboardInterrupt:
        print("\n  Benchmark interrupted.")
    finally:
        websocket.disconnect()

    # Final results
    print("\n\n[4/4] Benchmark Results")
    print("=" * 60)

    stats = monitor.get_statistics()

    print(f"\nThroughput:")
    print(f"  Total ticks processed: {tick_count[0]}")
    print(f"  Total inferences: {inference_count[0]}")
    print(f"  Ticks/second: {tick_count[0] / (time.time() - start_time[0]):.1f}")

    print(f"\nLatency Statistics:")
    print(f"  Average: {stats['avg_ms']:.2f} ms")
    print(f"  Min: {stats['min_ms']:.2f} ms")
    print(f"  Max: {stats['max_ms']:.2f} ms")
    print(f"  P50: {stats['p50_ms']:.2f} ms")
    print(f"  P95: {stats['p95_ms']:.2f} ms")
    print(f"  P99: {stats['p99_ms']:.2f} ms")

    # Target check
    print(f"\nTarget Check:")
    target_met = stats['avg_ms'] < target_latency_ms
    print(f"  Target: {target_latency_ms} ms")
    print(f"  Achieved: {stats['avg_ms']:.2f} ms")
    print(f"  Status: {'PASS' if target_met else 'FAIL'}")

    print("\n" + "=" * 60)

    return {
        'duration_seconds': duration_seconds,
        'tick_interval_ms': tick_interval_ms,
        'target_latency_ms': target_latency_ms,
        'total_ticks': tick_count[0],
        'total_inferences': inference_count[0],
        'ticks_per_second': tick_count[0] / max(time.time() - start_time[0], 0.001),
        'latency_stats': stats,
        'target_met': target_met
    }


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="HFT Layer Latency Benchmark")

    parser.add_argument(
        '--duration',
        type=int,
        default=30,
        help='Benchmark duration in seconds (default: 30)'
    )

    parser.add_argument(
        '--interval',
        type=int,
        default=10,
        help='Tick interval in milliseconds (default: 10)'
    )

    parser.add_argument(
        '--target-latency',
        type=float,
        default=100.0,
        help='Target maximum latency in ms (default: 100)'
    )

    parser.add_argument(
        '--base-price',
        type=float,
        default=50000.0,
        help='Base price for mock data (default: 50000)'
    )

    args = parser.parse_args()

    results = run_benchmark(
        duration_seconds=args.duration,
        tick_interval_ms=args.interval,
        target_latency_ms=args.target_latency,
        base_price=args.base_price
    )

    # Exit with error code if target not met
    exit_code = 0 if results['target_met'] else 1
    exit(exit_code)


if __name__ == "__main__":
    main()
