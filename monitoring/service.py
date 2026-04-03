"""
Monitoring Microservice - WebSocket Bridge
Reads from shared memory and broadcasts to React dashboard
"""

import asyncio
import json
import time
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import websockets
from websockets.server import serve
from engine.shared_memory.ipc import LockFreeRingBuffer, SharedMemoryPool, KillSwitch
from engine.config import DASHBOARD_CONFIG


class MonitoringService:
    """
    Monitoring service bridges shared memory to WebSocket
    - Reads from all process ring buffers
    - Aggregates metrics
    - Broadcasts to dashboard via WebSocket
    - Handles kill switch commands from dashboard
    """
    
    def __init__(self):
        """Initialize monitoring service"""
        self.clients = set()
        
        # Connect to shared memory (read-only)
        try:
            self.sentinel_out = LockFreeRingBuffer("sentinel_out", size=4096)
            self.sonar_out = LockFreeRingBuffer("sonar_out", size=4096)
            self.oracle_out = LockFreeRingBuffer("oracle_out", size=4096)
            self.execution_out = LockFreeRingBuffer("execution_out", size=4096)
            self.data_pool = SharedMemoryPool("data_pool", size_mb=64)
            self.kill_switch = KillSwitch()
            
            print("[Monitoring] Connected to shared memory")
        except Exception as e:
            print(f"[Monitoring] Error connecting to shared memory: {e}")
            print("[Monitoring] Make sure trading engine is running first")
            raise
        
        # Aggregated state
        self.state = {
            'sentinel': {
                'rtt_us': 0.0,
                'cpu_percent': 0.0,
                'emergency_status': 'GREEN',
                'otr': 0.0
            },
            'sonar': {
                'regime': 'STANDBY',
                'entropy_score': 0.0
            },
            'oracle': {
                'signal_count': 0,
                'wobi': 0.0,
                'liquidity_score': 0.0,
                'last_signal': None
            },
            'execution': {
                'order_count': 0,
                'fill_count': 0,
                'cancel_count': 0,
                'fill_rate': 0.0,
                'otr': 0.0
            },
            'kill_switch_active': False
        }
    
    async def register_client(self, websocket):
        """Register new WebSocket client"""
        self.clients.add(websocket)
        print(f"[Monitoring] Client connected: {websocket.remote_address}")
        
        # Send initial state
        await websocket.send(json.dumps({
            'type': 'initial_state',
            'data': self.state
        }))
    
    async def unregister_client(self, websocket):
        """Unregister WebSocket client"""
        self.clients.discard(websocket)
        print(f"[Monitoring] Client disconnected: {websocket.remote_address}")
    
    async def broadcast(self, message: dict):
        """Broadcast message to all connected clients"""
        if self.clients:
            message_json = json.dumps(message)
            await asyncio.gather(
                *[client.send(message_json) for client in self.clients],
                return_exceptions=True
            )
    
    def read_shared_memory(self):
        """Read data from all process ring buffers"""
        updated = False
        
        # Read from Sentinel
        msg = self.sentinel_out.read()
        if msg and msg.msg_type == 0:  # Health metrics
            data_bytes = self.data_pool.read(msg.data_offset, msg.data_length)
            data_str = data_bytes.decode()
            parts = data_str.split(',')
            if len(parts) >= 4:
                self.state['sentinel']['rtt_us'] = float(parts[1])
                self.state['sentinel']['cpu_percent'] = float(parts[2])
                self.state['sentinel']['emergency_status'] = parts[3]
                updated = True
        
        # Read from Sonar
        msg = self.sonar_out.read()
        if msg and msg.msg_type == 1:  # Regime data
            data_bytes = self.data_pool.read(msg.data_offset, msg.data_length)
            data_str = data_bytes.decode()
            parts = data_str.split(',')
            if len(parts) >= 3:
                self.state['sonar']['regime'] = parts[1]
                self.state['sonar']['entropy_score'] = float(parts[2])
                updated = True
        
        # Read from Oracle
        msg = self.oracle_out.read()
        if msg and msg.msg_type == 3:  # Signal
            data_bytes = self.data_pool.read(msg.data_offset, msg.data_length)
            signal_dict = json.loads(data_bytes.decode())
            self.state['oracle']['signal_count'] += 1
            self.state['oracle']['wobi'] = signal_dict.get('wobi', 0.0)
            self.state['oracle']['liquidity_score'] = signal_dict.get('liquidity_score', 0.0)
            self.state['oracle']['last_signal'] = signal_dict
            updated = True
        
        # Read from Execution
        msg = self.execution_out.read()
        if msg and msg.msg_type == 4:  # Execution stats
            data_bytes = self.data_pool.read(msg.data_offset, msg.data_length)
            stats_dict = json.loads(data_bytes.decode())
            self.state['execution'].update(stats_dict)
            updated = True
        
        # Check kill switch status
        self.state['kill_switch_active'] = self.kill_switch.is_active()
        
        return updated
    
    async def handle_client_message(self, websocket, message: str):
        """Handle messages from dashboard"""
        try:
            data = json.loads(message)
            msg_type = data.get('type')
            
            if msg_type == 'kill_switch':
                # Activate kill switch
                action = data.get('action')
                if action == 'activate':
                    self.kill_switch.set_active(True)
                    print("[Monitoring] KILL SWITCH ACTIVATED by dashboard")
                    await self.broadcast({
                        'type': 'kill_switch_activated',
                        'timestamp': time.time()
                    })
                elif action == 'deactivate':
                    self.kill_switch.set_active(False)
                    print("[Monitoring] Kill switch deactivated")
            
            elif msg_type == 'ping':
                # Respond to ping
                await websocket.send(json.dumps({'type': 'pong'}))
        
        except Exception as e:
            print(f"[Monitoring] Error handling client message: {e}")
    
    async def websocket_handler(self, websocket):
        """Handle WebSocket connection"""
        await self.register_client(websocket)
        
        try:
            async for message in websocket:
                await self.handle_client_message(websocket, message)
        except websockets.exceptions.ConnectionClosed:
            pass
        finally:
            await self.unregister_client(websocket)
    
    async def broadcast_loop(self):
        """Continuously read shared memory and broadcast updates"""
        print("[Monitoring] Starting broadcast loop...")
        
        while True:
            try:
                # Read from shared memory
                updated = self.read_shared_memory()
                
                # Broadcast if data updated
                if updated and self.clients:
                    await self.broadcast({
                        'type': 'state_update',
                        'timestamp': time.time(),
                        'data': self.state
                    })
                
                # Update interval (50ms target)
                await asyncio.sleep(DASHBOARD_CONFIG['update_interval_ms'] / 1000.0)
            
            except Exception as e:
                print(f"[Monitoring] Error in broadcast loop: {e}")
                await asyncio.sleep(0.1)
    
    async def start_server(self):
        """Start WebSocket server"""
        host = DASHBOARD_CONFIG['websocket_host']
        port = DASHBOARD_CONFIG['websocket_port']
        
        print(f"[Monitoring] Starting WebSocket server on {host}:{port}")
        
        async with serve(self.websocket_handler, host, port):
            print(f"[Monitoring] WebSocket server running on ws://{host}:{port}")
            print("[Monitoring] Waiting for dashboard connections...")
            
            # Start broadcast loop
            await self.broadcast_loop()
    
    def run(self):
        """Run monitoring service"""
        try:
            asyncio.run(self.start_server())
        except KeyboardInterrupt:
            print("\n[Monitoring] Shutdown by user")
        finally:
            self.cleanup()
    
    def cleanup(self):
        """Cleanup resources"""
        print("[Monitoring] Cleaning up...")
        try:
            self.sentinel_out.close()
            self.sonar_out.close()
            self.oracle_out.close()
            self.execution_out.close()
            self.data_pool.close()
            self.kill_switch.close()
        except:
            pass


if __name__ == "__main__":
    service = MonitoringService()
    service.run()
