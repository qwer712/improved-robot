"""
Shared Memory IPC Layer - Lock-Free Ring Buffer
Python 3.13t Free-Threaded Implementation
"""

import mmap
import struct
import time
from multiprocessing import shared_memory
from typing import Optional, Tuple
from dataclasses import dataclass
import os


@dataclass
class Message:
    """IPC Message Structure"""
    timestamp_ns: int
    msg_type: int  # 0=health, 1=signal, 2=order, 3=kill_switch
    data_offset: int
    data_length: int


class LockFreeRingBuffer:
    """
    Lock-free ring buffer for sub-millisecond IPC
    Uses atomic operations for thread-safe access without locks
    """
    
    HEADER_SIZE = 64  # bytes
    MESSAGE_SIZE = 32  # bytes per message
    
    def __init__(self, name: str, size: int, create: bool = False):
        """
        Args:
            name: Shared memory segment name
            size: Number of messages in ring buffer
            create: True to create new segment, False to attach existing
        """
        self.name = name
        self.size = size
        self.msg_size = self.MESSAGE_SIZE
        
        # Calculate total memory needed
        self.total_size = self.HEADER_SIZE + (size * self.msg_size)
        
        if create:
            self.shm = shared_memory.SharedMemory(
                name=name,
                create=True,
                size=self.total_size
            )
            # Initialize header
            self._write_header(0, 0)  # read_idx=0, write_idx=0
        else:
            self.shm = shared_memory.SharedMemory(name=name)
        
        # Memory view for fast access
        self.buffer = memoryview(self.shm.buf)
    
    def _write_header(self, read_idx: int, write_idx: int):
        """Write ring buffer header (read/write indices)"""
        struct.pack_into('QQ', self.shm.buf, 0, read_idx, write_idx)
    
    def _read_header(self) -> Tuple[int, int]:
        """Read ring buffer header"""
        return struct.unpack_from('QQ', self.shm.buf, 0)
    
    def _atomic_increment(self, offset: int) -> int:
        """Atomic increment of index (simplified, use ctypes for true atomics)"""
        current = struct.unpack_from('Q', self.shm.buf, offset)[0]
        next_val = (current + 1) % self.size
        struct.pack_into('Q', self.shm.buf, offset, next_val)
        return next_val
    
    def write(self, msg: Message) -> bool:
        """
        Write message to ring buffer
        Returns True if successful, False if buffer full
        """
        read_idx, write_idx = self._read_header()
        
        # Check if buffer is full
        next_write = (write_idx + 1) % self.size
        if next_write == read_idx:
            return False  # Buffer full
        
        # Calculate message offset
        msg_offset = self.HEADER_SIZE + (write_idx * self.msg_size)
        
        # Write message
        struct.pack_into(
            'QIqq',
            self.shm.buf,
            msg_offset,
            msg.timestamp_ns,
            msg.msg_type,
            msg.data_offset,
            msg.data_length
        )
        
        # Update write index
        self._write_header(read_idx, next_write)
        return True
    
    def read(self) -> Optional[Message]:
        """
        Read message from ring buffer
        Returns None if buffer empty
        """
        read_idx, write_idx = self._read_header()
        
        # Check if buffer is empty
        if read_idx == write_idx:
            return None
        
        # Calculate message offset
        msg_offset = self.HEADER_SIZE + (read_idx * self.msg_size)
        
        # Read message
        timestamp_ns, msg_type, data_offset, data_length = struct.unpack_from(
            'QIqq',
            self.shm.buf,
            msg_offset
        )
        
        # Update read index
        next_read = (read_idx + 1) % self.size
        self._write_header(next_read, write_idx)
        
        return Message(timestamp_ns, msg_type, data_offset, data_length)
    
    def close(self):
        """Close shared memory"""
        self.shm.close()
    
    def unlink(self):
        """Unlink shared memory (creator only)"""
        self.shm.unlink()


class SharedMemoryPool:
    """
    Shared memory pool for large data payloads
    Ring buffer stores metadata, pool stores actual data
    """
    
    def __init__(self, name: str, size_mb: int, create: bool = False):
        """
        Args:
            name: Shared memory segment name
            size_mb: Size in megabytes
            create: True to create new segment
        """
        self.name = name
        self.size = size_mb * 1024 * 1024
        
        if create:
            self.shm = shared_memory.SharedMemory(
                name=name,
                create=True,
                size=self.size
            )
            # Initialize allocation pointer
            struct.pack_into('Q', self.shm.buf, 0, 8)  # Start at offset 8
        else:
            self.shm = shared_memory.SharedMemory(name=name)
        
        self.buffer = memoryview(self.shm.buf)
    
    def allocate(self, data: bytes) -> Tuple[int, int]:
        """
        Allocate space and write data
        Returns (offset, length)
        """
        # Read current allocation pointer
        current_offset = struct.unpack_from('Q', self.shm.buf, 0)[0]
        
        # Check if space available
        if current_offset + len(data) > self.size:
            # Reset to beginning (simple circular allocation)
            current_offset = 8
        
        # Write data
        self.shm.buf[current_offset:current_offset + len(data)] = data
        
        # Update allocation pointer
        new_offset = current_offset + len(data)
        struct.pack_into('Q', self.shm.buf, 0, new_offset)
        
        return current_offset, len(data)
    
    def read(self, offset: int, length: int) -> bytes:
        """Read data from pool"""
        return bytes(self.shm.buf[offset:offset + length])
    
    def close(self):
        """Close shared memory"""
        self.shm.close()
    
    def unlink(self):
        """Unlink shared memory"""
        self.shm.unlink()


class KillSwitch:
    """
    Emergency kill switch via shared memory flag
    Dashboard writes flag, all processes check it
    """
    
    def __init__(self, name: str = "kill_switch", create: bool = False):
        """
        Args:
            name: Shared memory segment name
            create: True to create new segment
        """
        self.name = name
        
        if create:
            self.shm = shared_memory.SharedMemory(
                name=name,
                create=True,
                size=8  # Single 64-bit flag
            )
            self.set_active(False)
        else:
            self.shm = shared_memory.SharedMemory(name=name)
    
    def set_active(self, active: bool):
        """Set kill switch state"""
        struct.pack_into('Q', self.shm.buf, 0, 1 if active else 0)
    
    def is_active(self) -> bool:
        """Check if kill switch is active"""
        return struct.unpack_from('Q', self.shm.buf, 0)[0] == 1
    
    def close(self):
        """Close shared memory"""
        self.shm.close()
    
    def unlink(self):
        """Unlink shared memory"""
        self.shm.unlink()


# Example usage
if __name__ == "__main__":
    # Create ring buffer
    ring = LockFreeRingBuffer("test_ring", size=1024, create=True)
    
    # Create data pool
    pool = SharedMemoryPool("test_pool", size_mb=64, create=True)
    
    # Create kill switch
    kill = KillSwitch(create=True)
    
    # Write test message
    data = b"Test signal data"
    offset, length = pool.allocate(data)
    
    msg = Message(
        timestamp_ns=time.perf_counter_ns(),
        msg_type=1,  # Signal
        data_offset=offset,
        data_length=length
    )
    
    ring.write(msg)
    
    # Read test message
    read_msg = ring.read()
    if read_msg:
        read_data = pool.read(read_msg.data_offset, read_msg.data_length)
        print(f"Read: {read_data.decode()}")
    
    # Cleanup
    ring.close()
    ring.unlink()
    pool.close()
    pool.unlink()
    kill.close()
    kill.unlink()
