"""
CPU Core Pinning - Linux sched_setaffinity
Prevents OS core migration and cache invalidation
"""

import os
import psutil
from typing import Set
from ..config import CPU_CORES


def pin_to_core(core_id: int, process_name: str = None):
    """
    Pin current process to specific CPU core
    
    Args:
        core_id: CPU core number (0-indexed)
        process_name: Optional process name for logging
    
    Raises:
        OSError: If core pinning fails
    """
    try:
        # Get current process
        pid = os.getpid()
        process = psutil.Process(pid)
        
        # Set CPU affinity (Linux only)
        if hasattr(os, 'sched_setaffinity'):
            os.sched_setaffinity(pid, {core_id})
            print(f"[CPU Pinning] {process_name or 'Process'} (PID {pid}) pinned to core {core_id}")
        else:
            # Fallback for non-Linux systems (development)
            print(f"[CPU Pinning] Warning: sched_setaffinity not available (non-Linux system)")
            print(f"[CPU Pinning] {process_name or 'Process'} would be pinned to core {core_id}")
        
        # Verify pinning
        if hasattr(os, 'sched_getaffinity'):
            affinity = os.sched_getaffinity(pid)
            if affinity != {core_id}:
                raise OSError(f"Failed to pin to core {core_id}, current affinity: {affinity}")
        
        # Set process priority (nice value)
        try:
            process.nice(-10)  # Higher priority (requires root/CAP_SYS_NICE)
            print(f"[CPU Pinning] Process priority set to -10 (high)")
        except psutil.AccessDenied:
            print(f"[CPU Pinning] Warning: Cannot set process priority (requires elevated privileges)")
        
    except Exception as e:
        print(f"[CPU Pinning] Error: {e}")
        raise


def get_available_cores() -> Set[int]:
    """Get list of available CPU cores"""
    return set(range(psutil.cpu_count(logical=True)))


def verify_core_availability():
    """Verify all required cores are available"""
    available = get_available_cores()
    required = set(CPU_CORES.values())
    
    if not required.issubset(available):
        missing = required - available
        raise RuntimeError(
            f"Required CPU cores not available. Missing: {missing}\n"
            f"Available cores: {available}\n"
            f"Required cores: {required}"
        )
    
    print(f"[CPU Pinning] Core availability verified")
    print(f"[CPU Pinning] Available cores: {sorted(available)}")
    print(f"[CPU Pinning] Required cores: {sorted(required)}")


def isolate_cores(core_ids: Set[int]):
    """
    Isolate CPU cores from OS scheduler (requires root)
    This prevents other processes from using these cores
    
    Note: This requires kernel boot parameter: isolcpus=<core_list>
    Example: isolcpus=0,1,2,3,4
    
    Args:
        core_ids: Set of core IDs to isolate
    """
    print(f"[CPU Pinning] Core isolation requested for cores: {sorted(core_ids)}")
    print(f"[CPU Pinning] To isolate cores, add to kernel boot parameters:")
    print(f"[CPU Pinning]   isolcpus={','.join(map(str, sorted(core_ids)))}")
    print(f"[CPU Pinning] Then reboot the system")


def get_core_stats(core_id: int) -> dict:
    """Get CPU core statistics"""
    cpu_percent = psutil.cpu_percent(interval=0.1, percpu=True)
    
    return {
        'core_id': core_id,
        'usage_percent': cpu_percent[core_id] if core_id < len(cpu_percent) else 0.0,
        'frequency_mhz': psutil.cpu_freq(percpu=True)[core_id].current if psutil.cpu_freq(percpu=True) else 0.0,
    }


def disable_cpu_frequency_scaling(core_id: int):
    """
    Disable CPU frequency scaling for consistent performance
    Requires root access
    
    Args:
        core_id: CPU core number
    """
    try:
        # Set CPU governor to 'performance' mode
        governor_path = f"/sys/devices/system/cpu/cpu{core_id}/cpufreq/scaling_governor"
        
        if os.path.exists(governor_path):
            with open(governor_path, 'w') as f:
                f.write('performance')
            print(f"[CPU Pinning] Core {core_id} set to 'performance' governor")
        else:
            print(f"[CPU Pinning] Warning: Cannot set CPU governor (requires root)")
    
    except PermissionError:
        print(f"[CPU Pinning] Warning: Cannot set CPU governor (requires root)")
    except Exception as e:
        print(f"[CPU Pinning] Error setting CPU governor: {e}")


# Module initialization
if __name__ == "__main__":
    print("=== CPU Pinning Test ===")
    verify_core_availability()
    
    # Test pinning to core 0
    pin_to_core(0, "Test Process")
    
    # Get core stats
    stats = get_core_stats(0)
    print(f"Core 0 stats: {stats}")
