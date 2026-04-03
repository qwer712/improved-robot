"""
Execution Process - Order Management & DhanHQ Integration
Pinned to CPU Core 3
"""

import time
import json
import uuid
from dataclasses import dataclass, asdict
from typing import Optional, Dict
from ..config import CPU_CORES, EXECUTION_CONFIG, LATENCY_CONFIG, BROKER_CONFIG
from .cpu_pinning import pin_to_core
from ..shared_memory.ipc import LockFreeRingBuffer, SharedMemoryPool, KillSwitch, Message


@dataclass
class Order:
    """Order record"""
    order_id: str
    client_order_id: str
    symbol: str
    side: str  # "BUY" or "SELL"
    qty: int
    price: float
    status: str  # "PENDING", "SENT", "ACKED", "FILLED", "CANCELED", "REJECTED"
    filled_qty: int
    avg_price: float
    timestamp_ns: int
    cancel_scheduled_ns: int  # For 200ms cancel logic


class ExecutionProcess:
    """
    Execution manages order lifecycle and broker communication
    - Places passive limit orders
    - 200ms cancel logic
    - OTR management
    - DhanHQ API integration
    - Target: < 1ms order placement latency
    """
    
    def __init__(self):
        """Initialize Execution process"""
        # Pin to dedicated core
        pin_to_core(CPU_CORES['execution'], "Execution")
        
        # Shared memory connections
        self.ring_in = LockFreeRingBuffer("execution_in", size=4096)
        self.ring_out = LockFreeRingBuffer("execution_out", size=4096, create=True)
        self.data_pool = SharedMemoryPool("data_pool", size_mb=64)
        self.kill_switch = KillSwitch()
        
        # Order tracking
        self.orders: Dict[str, Order] = {}
        self.order_count = 0
        self.fill_count = 0
        self.cancel_count = 0
        
        # Latency tracking
        self.latency_samples = []
        
        # OTR tracking
        self.orders_last_sec = 0
        self.trades_last_sec = 0
        self.last_otr_reset = time.perf_counter()
        
        print("[Execution] Initialized on core", CPU_CORES['execution'])
    
    def place_order_dhan(self, signal: dict) -> Optional[Order]:
        """
        Place order via DhanHQ API
        Uses passive limit order strategy
        """
        start_ns = time.perf_counter_ns()
        
        # Generate order IDs
        client_order_id = f"AVO1_{uuid.uuid4().hex[:12]}"
        
        # Determine side and contract
        side = "BUY"  # Long premium strategy
        symbol = signal['symbol']
        
        # Calculate limit price (passive - join the queue)
        if signal['direction'] == "CALL":
            # For calls, use ask price (passive buy)
            limit_price = signal.get('ask_price', 100.0)
        else:
            # For puts, use ask price (passive buy)
            limit_price = signal.get('ask_price', 100.0)
        
        # Create order record
        order = Order(
            order_id="",  # Will be filled by broker
            client_order_id=client_order_id,
            symbol=symbol,
            side=side,
            qty=1,  # Default lot size
            price=limit_price,
            status="PENDING",
            filled_qty=0,
            avg_price=0.0,
            timestamp_ns=time.perf_counter_ns(),
            cancel_scheduled_ns=time.perf_counter_ns() + (EXECUTION_CONFIG['cancel_timeout_ms'] * 1_000_000)
        )
        
        # TODO: Actual DhanHQ API call
        # response = dhan_api.place_order(
        #     tradingsymbol=symbol,
        #     exchange="NSE",
        #     transaction_type=side,
        #     quantity=order.qty,
        #     order_type="LIMIT",
        #     price=limit_price,
        #     product_type="INTRADAY",
        #     validity="DAY"
        # )
        
        # Simulate API call (remove in production)
        order.order_id = f"DHAN_{uuid.uuid4().hex[:8]}"
        order.status = "SENT"
        
        # Store order
        self.orders[client_order_id] = order
        self.order_count += 1
        self.orders_last_sec += 1
        
        # Measure latency
        end_ns = time.perf_counter_ns()
        latency_us = (end_ns - start_ns) / 1000.0
        self.latency_samples.append(latency_us)
        
        # Warn if exceeding target
        if latency_us > LATENCY_CONFIG['target_order_latency_us']:
            print(f"[Execution] Warning: Order latency {latency_us:.2f}μs exceeds target")
        
        print(f"[Execution] Order placed: {client_order_id} {side} {symbol} @ {limit_price:.2f} (latency: {latency_us:.2f}μs)")
        
        return order
    
    def cancel_order_dhan(self, order: Order):
        """
        Cancel order via DhanHQ API
        """
        if order.status not in ["SENT", "ACKED", "PARTIAL_FILLED"]:
            return
        
        # TODO: Actual DhanHQ API call
        # response = dhan_api.cancel_order(order_id=order.order_id)
        
        # Simulate cancel
        order.status = "CANCELED"
        self.cancel_count += 1
        
        print(f"[Execution] Order canceled: {order.client_order_id}")
    
    def check_200ms_cancel_logic(self):
        """
        Check if any orders need to be canceled (200ms timeout)
        This prevents orders from sitting unfilled
        """
        current_ns = time.perf_counter_ns()
        
        for order in list(self.orders.values()):
            if order.status in ["SENT", "ACKED"]:
                # Check if 200ms has passed
                if current_ns >= order.cancel_scheduled_ns:
                    print(f"[Execution] 200ms timeout reached for {order.client_order_id}")
                    self.cancel_order_dhan(order)
    
    def calculate_otr(self) -> float:
        """
        Calculate Order-to-Trade Ratio
        OTR = orders / trades
        """
        if self.trades_last_sec == 0:
            return float('inf') if self.orders_last_sec > 0 else 0.0
        
        return self.orders_last_sec / self.trades_last_sec
    
    def reset_otr_counters(self):
        """Reset OTR counters every second"""
        current_time = time.perf_counter()
        if current_time - self.last_otr_reset >= 1.0:
            self.orders_last_sec = 0
            self.trades_last_sec = 0
            self.last_otr_reset = current_time
    
    def log_execution_stats(self):
        """Log execution statistics"""
        if not self.latency_samples:
            return
        
        sorted_samples = sorted(self.latency_samples)
        p50 = sorted_samples[len(sorted_samples) // 2]
        p95 = sorted_samples[int(len(sorted_samples) * 0.95)]
        p99 = sorted_samples[int(len(sorted_samples) * 0.99)]
        avg = sum(self.latency_samples) / len(self.latency_samples)
        
        fill_rate = (self.fill_count / self.order_count * 100) if self.order_count > 0 else 0.0
        cancel_rate = (self.cancel_count / self.order_count * 100) if self.order_count > 0 else 0.0
        otr = self.calculate_otr()
        
        print(f"[Execution] Order latency: avg={avg:.2f}μs, p50={p50:.2f}μs, p95={p95:.2f}μs, p99={p99:.2f}μs")
        print(f"[Execution] Orders={self.order_count}, Fills={self.fill_count} ({fill_rate:.1f}%), Cancels={self.cancel_count} ({cancel_rate:.1f}%)")
        print(f"[Execution] Current OTR: {otr:.2f}")
        
        self.latency_samples.clear()
    
    def run(self):
        """Main Execution loop"""
        print("[Execution] Starting order management loop...")
        
        last_log_time = time.perf_counter()
        
        while True:
            loop_start_ns = time.perf_counter_ns()
            
            # Check kill switch
            if self.kill_switch.is_active():
                print("[Execution] KILL SWITCH ACTIVATED - Canceling all orders and shutting down")
                # Cancel all open orders
                for order in self.orders.values():
                    if order.status in ["SENT", "ACKED", "PARTIAL_FILLED"]:
                        self.cancel_order_dhan(order)
                break
            
            # Check 200ms cancel logic
            self.check_200ms_cancel_logic()
            
            # Reset OTR counters
            self.reset_otr_counters()
            
            # Read signals from Oracle
            msg = self.ring_in.read()
            if msg and msg.msg_type == 3:  # Signal from Oracle
                # Read signal data
                signal_bytes = self.data_pool.read(msg.data_offset, msg.data_length)
                signal_dict = json.loads(signal_bytes.decode())
                
                # Place order if conditions met
                if EXECUTION_CONFIG['passive_order_preference']:
                    order = self.place_order_dhan(signal_dict)
            
            # Broadcast execution stats to dashboard
            stats = {
                'timestamp_ns': time.perf_counter_ns(),
                'order_count': self.order_count,
                'fill_count': self.fill_count,
                'cancel_count': self.cancel_count,
                'otr': self.calculate_otr(),
                'fill_rate': (self.fill_count / self.order_count) if self.order_count > 0 else 0.0
            }
            stats_json = json.dumps(stats).encode()
            offset, length = self.data_pool.allocate(stats_json)
            
            out_msg = Message(
                timestamp_ns=time.perf_counter_ns(),
                msg_type=4,  # Execution stats
                data_offset=offset,
                data_length=length
            )
            self.ring_out.write(out_msg)
            
            # Log stats periodically
            current_time = time.perf_counter()
            if current_time - last_log_time >= LATENCY_CONFIG['log_interval_sec']:
                self.log_execution_stats()
                last_log_time = current_time
            
            # Brief sleep
            time.sleep(0.0001)  # 100μs
        
        print("[Execution] Shutdown complete")
    
    def cleanup(self):
        """Cleanup resources"""
        self.ring_in.close()
        self.ring_out.close()
        self.ring_out.unlink()
        self.data_pool.close()
        self.kill_switch.close()


if __name__ == "__main__":
    execution = ExecutionProcess()
    try:
        execution.run()
    except KeyboardInterrupt:
        print("\n[Execution] Interrupted by user")
    finally:
        execution.cleanup()
