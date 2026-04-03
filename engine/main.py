"""
AEGISVAULT OMEGA-ONE - Main Entry Point
Orchestrates all 5 processes with CPU pinning
"""

import os
import sys
import time
import signal
import multiprocessing as mp
from .config import CPU_CORES, SHARED_MEMORY
from .shared_memory.ipc import LockFreeRingBuffer, SharedMemoryPool, KillSwitch
from .core.cpu_pinning import verify_core_availability


def run_sentinel():
    """Run Sentinel process"""
    from .core.sentinel import SentinelProcess
    sentinel = SentinelProcess()
    try:
        sentinel.run()
    except KeyboardInterrupt:
        pass
    finally:
        sentinel.cleanup()


def run_sonar():
    """Run Sonar process"""
    from .core.sonar import SonarProcess
    sonar = SonarProcess()
    try:
        sonar.run()
    except KeyboardInterrupt:
        pass
    finally:
        sonar.cleanup()


def run_oracle():
    """Run Oracle process"""
    from .core.oracle import OracleProcess
    oracle = OracleProcess()
    try:
        oracle.run()
    except KeyboardInterrupt:
        pass
    finally:
        oracle.cleanup()


def run_execution():
    """Run Execution process"""
    from .core.execution import ExecutionProcess
    execution = ExecutionProcess()
    try:
        execution.run()
    except KeyboardInterrupt:
        pass
    finally:
        execution.cleanup()


def initialize_shared_memory():
    """Initialize all shared memory segments"""
    print("[Main] Initializing shared memory...")
    
    try:
        # Create ring buffers
        sentinel_in = LockFreeRingBuffer("sentinel_in", size=4096, create=True)
        sentinel_out = LockFreeRingBuffer("sentinel_out", size=4096, create=True)
        sonar_in = LockFreeRingBuffer("sonar_in", size=4096, create=True)
        sonar_out = LockFreeRingBuffer("sonar_out", size=4096, create=True)
        oracle_in = LockFreeRingBuffer("oracle_in", size=4096, create=True)
        oracle_out = LockFreeRingBuffer("oracle_out", size=4096, create=True)
        execution_in = LockFreeRingBuffer("execution_in", size=4096, create=True)
        execution_out = LockFreeRingBuffer("execution_out", size=4096, create=True)
        
        # Create data pool
        data_pool = SharedMemoryPool("data_pool", size_mb=SHARED_MEMORY['size_mb'], create=True)
        
        # Create kill switch
        kill_switch = KillSwitch(create=True)
        
        print("[Main] Shared memory initialized successfully")
        
        # Close (but don't unlink - processes will attach)
        sentinel_in.close()
        sentinel_out.close()
        sonar_in.close()
        sonar_out.close()
        oracle_in.close()
        oracle_out.close()
        execution_in.close()
        execution_out.close()
        data_pool.close()
        kill_switch.close()
        
        return True
    
    except Exception as e:
        print(f"[Main] Error initializing shared memory: {e}")
        return False


def cleanup_shared_memory():
    """Cleanup all shared memory segments"""
    print("[Main] Cleaning up shared memory...")
    
    try:
        # Unlink all segments
        segments = [
            "sentinel_in", "sentinel_out",
            "sonar_in", "sonar_out",
            "oracle_in", "oracle_out",
            "execution_in", "execution_out",
            "data_pool", "kill_switch"
        ]
        
        for seg_name in segments:
            try:
                if seg_name == "data_pool":
                    pool = SharedMemoryPool(seg_name, size_mb=1)
                    pool.close()
                    pool.unlink()
                elif seg_name == "kill_switch":
                    ks = KillSwitch()
                    ks.close()
                    ks.unlink()
                else:
                    ring = LockFreeRingBuffer(seg_name, size=1)
                    ring.close()
                    ring.unlink()
            except:
                pass  # Segment may not exist
        
        print("[Main] Shared memory cleaned up")
    
    except Exception as e:
        print(f"[Main] Error cleaning up shared memory: {e}")


def signal_handler(signum, frame):
    """Handle shutdown signals"""
    print(f"\n[Main] Received signal {signum}, initiating shutdown...")
    
    # Activate kill switch
    try:
        kill_switch = KillSwitch()
        kill_switch.set_active(True)
        kill_switch.close()
        print("[Main] Kill switch activated")
    except:
        pass
    
    sys.exit(0)


def main():
    """Main entry point"""
    print("=" * 60)
    print("AEGISVAULT OMEGA-ONE Trading Engine")
    print("Python 3.13t Free-Threaded | Multi-Core Architecture")
    print("=" * 60)
    print()
    
    # Register signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Verify CPU core availability
    try:
        verify_core_availability()
    except RuntimeError as e:
        print(f"[Main] ERROR: {e}")
        sys.exit(1)
    
    # Cleanup any existing shared memory
    cleanup_shared_memory()
    time.sleep(0.5)
    
    # Initialize shared memory
    if not initialize_shared_memory():
        print("[Main] Failed to initialize shared memory")
        sys.exit(1)
    
    time.sleep(1)
    
    # Start all processes
    print("[Main] Starting processes...")
    print()
    
    processes = []
    
    try:
        # Start Sentinel (Core 0)
        p_sentinel = mp.Process(target=run_sentinel, name="Sentinel")
        p_sentinel.start()
        processes.append(("Sentinel", p_sentinel))
        time.sleep(0.5)
        
        # Start Sonar (Core 1)
        p_sonar = mp.Process(target=run_sonar, name="Sonar")
        p_sonar.start()
        processes.append(("Sonar", p_sonar))
        time.sleep(0.5)
        
        # Start Oracle (Core 2)
        p_oracle = mp.Process(target=run_oracle, name="Oracle")
        p_oracle.start()
        processes.append(("Oracle", p_oracle))
        time.sleep(0.5)
        
        # Start Execution (Core 3)
        p_execution = mp.Process(target=run_execution, name="Execution")
        p_execution.start()
        processes.append(("Execution", p_execution))
        time.sleep(0.5)
        
        print()
        print("[Main] All processes started successfully")
        print()
        print("Process Status:")
        for name, proc in processes:
            status = "Running" if proc.is_alive() else "Stopped"
            print(f"  {name:12} (PID {proc.pid:6}) - {status}")
        print()
        print("=" * 60)
        print("Trading engine is running")
        print("Press Ctrl+C to stop")
        print("=" * 60)
        print()
        
        # Monitor processes
        while True:
            time.sleep(5)
            
            # Check if any process died
            for name, proc in processes:
                if not proc.is_alive():
                    print(f"[Main] WARNING: {name} process died!")
            
            # Check kill switch
            try:
                kill_switch = KillSwitch()
                if kill_switch.is_active():
                    print("[Main] Kill switch detected, shutting down...")
                    kill_switch.close()
                    break
                kill_switch.close()
            except:
                pass
    
    except KeyboardInterrupt:
        print("\n[Main] Shutdown initiated by user")
    
    finally:
        # Terminate all processes
        print("[Main] Terminating processes...")
        for name, proc in processes:
            if proc.is_alive():
                print(f"[Main] Terminating {name}...")
                proc.terminate()
                proc.join(timeout=5)
                if proc.is_alive():
                    print(f"[Main] Force killing {name}...")
                    proc.kill()
        
        # Cleanup shared memory
        time.sleep(1)
        cleanup_shared_memory()
        
        print("[Main] Shutdown complete")
        print()


if __name__ == "__main__":
    # Set multiprocessing start method
    mp.set_start_method('spawn', force=True)
    main()
