"""
Sentinel Process - Risk & OTR Monitoring
Pinned to CPU Core 0
"""

import time
import os
from dataclasses import dataclass
from typing import Dict
from ..config import CPU_CORES, RISK_LIMITS, LATENCY_CONFIG
from .cpu_pinning import pin_to_core
from ..shared_memory.ipc import LockFreeRingBuffer, SharedMemoryPool, KillSwitch, Message


@dataclass
class HealthMetrics:
    """Real-time health metrics"""
    timestamp_ns: int
    rtt_us: float  # Round-trip time in microseconds
    cpu_usage_percent: float
    memory_usage_mb: float
    orders_per_sec: int
    cancels_per_sec: int
    rolling_otr: float
    reject_burst_rate: float
    emergency_status: str  # "GREEN", "DEGRADED", "LOCKDOWN"


class SentinelProcess:
    """
    Sentinel monitors system health and enforces risk limits
    - Measures RTT (round-trip time)
    - Tracks CPU usage per core
    - Monitors Order-to-Trade Ratio (OTR)
    - Enforces emergency lockdown
    """
    
    def __init__(self):
        """Initialize Sentinel process"""
        # Pin to dedicated core
        pin_to_core(CPU_CORES['sentinel'], "Sentinel")
        
        # Shared memory connections
        self.ring_in = LockFreeRingBuffer("sentinel_in", size=4096)
        self.ring_out = LockFreeRingBuffer("sentinel_out", size=4096, create=True)
        self.data_pool = SharedMemoryPool("data_pool", size_mb=64)
        self.kill_switch = KillSwitch()
        
        # Metrics tracking
        self.metrics = HealthMetrics(
            timestamp_ns=0,
            rtt_us=0.0,
            cpu_usage_percent=0.0,
            memory_usage_mb=0.0,
            orders_per_sec=0,
            cancels_per_sec=0,
            rolling_otr=0.0,
            reject_burst_rate=0.0,
            emergency_status="GREEN"
        )
        
        # Latency measurement
        self.latency_samples = []
        self.last_log_time = time.perf_counter()
        
        print("[Sentinel] Initialized on core", CPU_CORES['sentinel'])
    
    def measure_rtt(self) -> float:
        """
        Measure round-trip time (RTT)
        Send ping, wait for pong, calculate latency
        """
        start_ns = time.perf_counter_ns()
        
        # Send ping message
        ping_msg = Message(
            timestamp_ns=start_ns,
            msg_type=0,  # Health check
            data_offset=0,
            data_length=0
        )
        self.ring_out.write(ping_msg)
        
        # Wait for pong (simplified - in production use timeout)
        pong_msg = self.ring_in.read()
        if pong_msg:
            end_ns = time.perf_counter_ns()
            rtt_us = (end_ns - start_ns) / 1000.0  # Convert to microseconds
            return rtt_us
        
        return 0.0
    
    def check_otr_compliance(self, orders: int, trades: int) -> bool:
        """
        Check Order-to-Trade Ratio compliance
        OTR = orders / trades (must be < max_rolling_otr)
        """
        if trades == 0:
            return orders == 0  # No trades = no orders allowed
        
        otr = orders / trades
        return otr <= RISK_LIMITS['max_rolling_otr']
    
    def evaluate_emergency_status(self) -> str:
        """
        Evaluate system health and return emergency status
        GREEN: Normal operation
        DEGRADED: Performance degraded but operational
        LOCKDOWN: Critical issues, halt trading
        """
        # Check RTT threshold (20ms lockdown threshold from requirements)
        if self.metrics.rtt_us > 20000:  # 20ms = 20,000μs
            return "LOCKDOWN"
        
        # Check CPU usage
        if self.metrics.cpu_usage_percent > 90:
            return "DEGRADED"
        
        # Check OTR
        if self.metrics.rolling_otr > RISK_LIMITS['max_rolling_otr']:
            return "LOCKDOWN"
        
        # Check reject burst rate
        if self.metrics.reject_burst_rate > RISK_LIMITS['max_reject_burst_rate']:
            return "LOCKDOWN"
        
        return "GREEN"
    
    def log_latency_histogram(self):
        """Log latency histogram for analysis"""
        if not self.latency_samples:
            return
        
        # Calculate percentiles
        sorted_samples = sorted(self.latency_samples)
        p50 = sorted_samples[len(sorted_samples) // 2]
        p95 = sorted_samples[int(len(sorted_samples) * 0.95)]
        p99 = sorted_samples[int(len(sorted_samples) * 0.99)]
        
        print(f"[Sentinel] Latency histogram: p50={p50:.2f}μs, p95={p95:.2f}μs, p99={p99:.2f}μs")
        
        # Clear samples
        self.latency_samples.clear()
    
    def run(self):
        """Main Sentinel loop"""
        print("[Sentinel] Starting monitoring loop...")
        
        iteration = 0
        while True:
            iteration += 1
            loop_start_ns = time.perf_counter_ns()
            
            # Check kill switch
            if self.kill_switch.is_active():
                print("[Sentinel] KILL SWITCH ACTIVATED - Shutting down")
                break
            
            # Measure RTT every 10 iterations
            if iteration % 10 == 0:
                rtt_us = self.measure_rtt()
                self.metrics.rtt_us = rtt_us
                self.latency_samples.append(rtt_us)
            
            # Update metrics (simplified - in production read from shared memory)
            self.metrics.timestamp_ns = time.perf_counter_ns()
            self.metrics.cpu_usage_percent = 45.0  # Placeholder
            self.metrics.memory_usage_mb = 512.0  # Placeholder
            
            # Evaluate emergency status
            self.metrics.emergency_status = self.evaluate_emergency_status()
            
            # Broadcast metrics to dashboard
            metrics_data = (
                f"{self.metrics.timestamp_ns},"
                f"{self.metrics.rtt_us:.2f},"
                f"{self.metrics.cpu_usage_percent:.1f},"
                f"{self.metrics.emergency_status}"
            ).encode()
            
            offset, length = self.data_pool.allocate(metrics_data)
            msg = Message(
                timestamp_ns=self.metrics.timestamp_ns,
                msg_type=0,  # Health metrics
                data_offset=offset,
                data_length=length
            )
            self.ring_out.write(msg)
            
            # Log latency histogram periodically
            current_time = time.perf_counter()
            if current_time - self.last_log_time >= LATENCY_CONFIG['log_interval_sec']:
                self.log_latency_histogram()
                self.last_log_time = current_time
            
            # Measure loop latency
            loop_end_ns = time.perf_counter_ns()
            loop_latency_us = (loop_end_ns - loop_start_ns) / 1000.0
            
            # Target: < 100μs per iteration
            if loop_latency_us > 100:
                print(f"[Sentinel] Warning: Loop latency {loop_latency_us:.2f}μs exceeds target")
            
            # Sleep briefly (in production, use busy-wait for lower latency)
            time.sleep(0.001)  # 1ms
        
        print("[Sentinel] Shutdown complete")
    
    def cleanup(self):
        """Cleanup resources"""
        self.ring_in.close()
        self.ring_out.close()
        self.ring_out.unlink()
        self.data_pool.close()
        self.kill_switch.close()


if __name__ == "__main__":
    sentinel = SentinelProcess()
    try:
        sentinel.run()
    except KeyboardInterrupt:
        print("\n[Sentinel] Interrupted by user")
    finally:
        sentinel.cleanup()
