"""
Oracle Process - Signal Calculation (WOBI, Microstructure)
Pinned to CPU Core 2
"""

import time
import json
from dataclasses import dataclass, asdict
from typing import Optional, Dict
from ..config import CPU_CORES, STRATEGY_CONFIG, LATENCY_CONFIG
from .cpu_pinning import pin_to_core
from ..shared_memory.ipc import LockFreeRingBuffer, SharedMemoryPool, KillSwitch, Message


@dataclass
class MarketData:
    """Market data snapshot"""
    timestamp_ns: int
    symbol: str
    bid_price: float
    ask_price: float
    bid_qty: int
    ask_qty: int
    last_price: float
    volume: int


@dataclass
class Signal:
    """Trading signal"""
    signal_id: str
    timestamp_ns: int
    symbol: str
    direction: str  # "CALL" or "PUT"
    strength: float  # 0.0 - 1.0
    wobi: float  # Weighted Order Book Imbalance
    liquidity_score: float
    regime: str  # From Sonar
    confidence: float
    expected_move: float


class OracleProcess:
    """
    Oracle generates trading signals from market microstructure
    - Calculates WOBI (Weighted Order Book Imbalance)
    - Analyzes liquidity
    - Generates signals with confidence scores
    - Target: < 500μs signal generation latency
    """
    
    def __init__(self):
        """Initialize Oracle process"""
        # Pin to dedicated core
        pin_to_core(CPU_CORES['oracle'], "Oracle")
        
        # Shared memory connections
        self.ring_in = LockFreeRingBuffer("oracle_in", size=4096)
        self.ring_out = LockFreeRingBuffer("oracle_out", size=4096, create=True)
        self.data_pool = SharedMemoryPool("data_pool", size_mb=64)
        self.kill_switch = KillSwitch()
        
        # State tracking
        self.current_regime = "STANDBY"
        self.signal_count = 0
        self.latency_samples = []
        
        # WOBI history for baseline calculation
        self.wobi_history = []
        self.max_history = 200
        
        print("[Oracle] Initialized on core", CPU_CORES['oracle'])
    
    def calculate_wobi(self, market_data: MarketData) -> float:
        """
        Calculate Weighted Order Book Imbalance (WOBI)
        WOBI = (bid_qty - ask_qty) / (bid_qty + ask_qty)
        Range: -1.0 (ask pressure) to +1.0 (bid pressure)
        """
        total_qty = market_data.bid_qty + market_data.ask_qty
        if total_qty == 0:
            return 0.0
        
        wobi = (market_data.bid_qty - market_data.ask_qty) / total_qty
        
        # Update history
        self.wobi_history.append(wobi)
        if len(self.wobi_history) > self.max_history:
            self.wobi_history.pop(0)
        
        return wobi
    
    def calculate_liquidity_score(self, market_data: MarketData) -> float:
        """
        Calculate liquidity score based on:
        - Spread tightness
        - Order book depth
        - Volume
        Returns: 0.0 (poor) to 1.0 (excellent)
        """
        # Spread score (tighter = better)
        spread = market_data.ask_price - market_data.bid_price
        mid_price = (market_data.bid_price + market_data.ask_price) / 2
        spread_pct = spread / mid_price if mid_price > 0 else 1.0
        spread_score = max(0.0, 1.0 - (spread_pct * 100))  # Penalize wide spreads
        
        # Depth score (more = better)
        total_depth = market_data.bid_qty + market_data.ask_qty
        depth_score = min(1.0, total_depth / 1000.0)  # Normalize to 1000 lots
        
        # Volume score
        volume_score = min(1.0, market_data.volume / 10000.0)  # Normalize
        
        # Weighted average
        liquidity_score = (
            0.5 * spread_score +
            0.3 * depth_score +
            0.2 * volume_score
        )
        
        return max(0.0, min(1.0, liquidity_score))
    
    def detect_signal(self, market_data: MarketData, wobi: float, liquidity_score: float) -> Optional[Signal]:
        """
        Detect trading signal based on WOBI and market conditions
        Returns Signal if conditions met, None otherwise
        """
        # Need sufficient history for baseline
        if len(self.wobi_history) < 20:
            return None
        
        # Calculate WOBI z-score (deviation from baseline)
        wobi_mean = sum(self.wobi_history) / len(self.wobi_history)
        wobi_std = (sum((x - wobi_mean) ** 2 for x in self.wobi_history) / len(self.wobi_history)) ** 0.5
        
        if wobi_std < 0.01:  # Avoid division by zero
            wobi_std = 0.01
        
        wobi_zscore = (wobi - wobi_mean) / wobi_std
        
        # Signal strength based on z-score magnitude
        strength = min(1.0, abs(wobi_zscore) / 3.0)  # 3-sigma = max strength
        
        # Minimum thresholds
        min_strength = 0.4
        min_liquidity = 0.3
        
        # Check if signal is strong enough
        if strength < min_strength:
            return None
        
        if liquidity_score < min_liquidity:
            return None
        
        # Only trade in ATTACK or CAUTION regime
        if self.current_regime == "STANDBY":
            return None
        
        # Determine direction
        direction = "CALL" if wobi_zscore > 0 else "PUT"
        
        # Calculate confidence (combination of strength, liquidity, regime)
        regime_multiplier = 1.0 if self.current_regime == "ATTACK" else 0.7
        confidence = strength * liquidity_score * regime_multiplier
        confidence = max(0.0, min(1.0, confidence))
        
        # Minimum confidence threshold
        if confidence < 0.5:
            return None
        
        # Expected move (simplified - in production use volatility models)
        spread = market_data.ask_price - market_data.bid_price
        expected_move = spread * (1.0 + strength) * 2.0
        
        # Generate signal
        self.signal_count += 1
        signal = Signal(
            signal_id=f"sig_{self.signal_count}_{time.perf_counter_ns()}",
            timestamp_ns=time.perf_counter_ns(),
            symbol=market_data.symbol,
            direction=direction,
            strength=strength,
            wobi=wobi,
            liquidity_score=liquidity_score,
            regime=self.current_regime,
            confidence=confidence,
            expected_move=expected_move
        )
        
        return signal
    
    def process_market_data(self, market_data: MarketData) -> Optional[Signal]:
        """
        Process market data and generate signal
        Measures latency to ensure < 500μs target
        """
        start_ns = time.perf_counter_ns()
        
        # Calculate WOBI
        wobi = self.calculate_wobi(market_data)
        
        # Calculate liquidity score
        liquidity_score = self.calculate_liquidity_score(market_data)
        
        # Detect signal
        signal = self.detect_signal(market_data, wobi, liquidity_score)
        
        # Measure latency
        end_ns = time.perf_counter_ns()
        latency_us = (end_ns - start_ns) / 1000.0
        self.latency_samples.append(latency_us)
        
        # Warn if exceeding target
        if latency_us > LATENCY_CONFIG['target_signal_latency_us']:
            print(f"[Oracle] Warning: Signal latency {latency_us:.2f}μs exceeds target {LATENCY_CONFIG['target_signal_latency_us']}μs")
        
        return signal
    
    def log_latency_stats(self):
        """Log latency statistics"""
        if not self.latency_samples:
            return
        
        sorted_samples = sorted(self.latency_samples)
        p50 = sorted_samples[len(sorted_samples) // 2]
        p95 = sorted_samples[int(len(sorted_samples) * 0.95)]
        p99 = sorted_samples[int(len(sorted_samples) * 0.99)]
        avg = sum(self.latency_samples) / len(self.latency_samples)
        
        print(f"[Oracle] Signal latency: avg={avg:.2f}μs, p50={p50:.2f}μs, p95={p95:.2f}μs, p99={p99:.2f}μs")
        print(f"[Oracle] Signals generated: {self.signal_count}")
        
        self.latency_samples.clear()
    
    def run(self):
        """Main Oracle loop"""
        print("[Oracle] Starting signal generation loop...")
        
        last_log_time = time.perf_counter()
        
        while True:
            loop_start_ns = time.perf_counter_ns()
            
            # Check kill switch
            if self.kill_switch.is_active():
                print("[Oracle] KILL SWITCH ACTIVATED - Shutting down")
                break
            
            # Read messages from ring buffer
            msg = self.ring_in.read()
            if msg:
                # Read data from pool
                data_bytes = self.data_pool.read(msg.data_offset, msg.data_length)
                
                # Parse message type
                if msg.msg_type == 1:  # Regime update from Sonar
                    data_str = data_bytes.decode()
                    parts = data_str.split(',')
                    if len(parts) >= 2:
                        self.current_regime = parts[1]
                        print(f"[Oracle] Regime updated: {self.current_regime}")
                
                elif msg.msg_type == 2:  # Market data
                    # Parse market data (simplified - in production use proper serialization)
                    try:
                        data_dict = json.loads(data_bytes.decode())
                        market_data = MarketData(**data_dict)
                        
                        # Process and generate signal
                        signal = self.process_market_data(market_data)
                        
                        if signal:
                            # Broadcast signal to Execution
                            signal_json = json.dumps(asdict(signal)).encode()
                            offset, length = self.data_pool.allocate(signal_json)
                            
                            out_msg = Message(
                                timestamp_ns=signal.timestamp_ns,
                                msg_type=3,  # Signal
                                data_offset=offset,
                                data_length=length
                            )
                            self.ring_out.write(out_msg)
                            
                            print(f"[Oracle] Signal generated: {signal.direction} {signal.symbol} confidence={signal.confidence:.2f}")
                    
                    except Exception as e:
                        print(f"[Oracle] Error processing market data: {e}")
            
            # Log latency stats periodically
            current_time = time.perf_counter()
            if current_time - last_log_time >= LATENCY_CONFIG['log_interval_sec']:
                self.log_latency_stats()
                last_log_time = current_time
            
            # Measure loop latency
            loop_end_ns = time.perf_counter_ns()
            loop_latency_us = (loop_end_ns - loop_start_ns) / 1000.0
            
            # Brief sleep (in production, use busy-wait for lower latency)
            time.sleep(0.0001)  # 100μs
        
        print("[Oracle] Shutdown complete")
    
    def cleanup(self):
        """Cleanup resources"""
        self.ring_in.close()
        self.ring_out.close()
        self.ring_out.unlink()
        self.data_pool.close()
        self.kill_switch.close()


if __name__ == "__main__":
    oracle = OracleProcess()
    try:
        oracle.run()
    except KeyboardInterrupt:
        print("\n[Oracle] Interrupted by user")
    finally:
        oracle.cleanup()
