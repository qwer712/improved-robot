# AEGISVAULT OMEGA-ONE Trading Bot

High-performance, low-latency trading engine with real-time observation dashboard.

## Architecture

### Multi-Process Design
- **Sentinel Process** (Core 0): Risk & OTR monitoring
- **Sonar Process** (Core 1): Market entropy / regime detection
- **Oracle Process** (Core 2): Signal calculation (WOBI, microstructure)
- **Execution Process** (Core 3): Order placement & management
- **Monitoring Service** (Core 4): WebSocket bridge to dashboard

### Technology Stack
- **Engine**: Python 3.13t (Free-threaded, no GIL)
- **IPC**: Shared memory + lock-free ring buffers
- **Dashboard**: React + Vite + WebSocket
- **Deployment**: Docker + Google Cloud
- **OS**: Ubuntu Linux (CPU pinning via sched_setaffinity)

## Requirements

### System
- Python 3.13t (free-threaded build)
- Linux (Ubuntu 20.04+)
- Multi-core CPU (minimum 5 cores)
- 8GB+ RAM

### Python Dependencies
```bash
# Install Python 3.13t first
pip install numpy websockets fastapi uvicorn aiohttp
```

### Node.js Dependencies
```bash
cd dashboard
npm install
```

## Quick Start

### 1. Build Docker Images
```bash
docker-compose build
```

### 2. Run System
```bash
docker-compose up
```

### 3. Access Dashboard
```
http://localhost:3000
```

## Configuration

### CPU Core Assignment
Edit `engine/config.py`:
```python
CPU_CORES = {
    'sentinel': 0,
    'sonar': 1,
    'oracle': 2,
    'execution': 3,
    'monitoring': 4
}
```

### Risk Limits
Edit `engine/config.py`:
```python
RISK_LIMITS = {
    'max_loss_per_trade': 1500.0,
    'max_daily_drawdown': 10000.0,
    'max_orders_per_sec': 5,
    'max_rolling_otr': 8.0
}
```

## Monitoring

### Dashboard Panels
1. **Sentinel**: RTT graphs, CPU usage, emergency status
2. **Sonar**: Market regime, entropy scores
3. **Oracle**: WOBI heatmap, signal strength
4. **Execution**: Fill rates, OTR status

### Emergency Kill Switch
Click red "EMERGENCY STOP" button in dashboard to halt all trading immediately.

## Performance

### Target Latencies
- Signal generation: < 500μs
- Order placement: < 1ms
- IPC communication: < 100μs
- Dashboard update: < 50ms

### Latency Measurement
All latencies logged to `logs/latency_histogram.log`

## Deployment

### Google Cloud
```bash
# Deploy to GCP
./deployment/deploy_gcp.sh
```

### Production Checklist
- [ ] Python 3.13t installed
- [ ] CPU isolation configured
- [ ] Shared memory limits increased
- [ ] Network latency optimized
- [ ] DhanHQ API credentials configured
- [ ] Risk limits reviewed
- [ ] Kill switch tested

## License
Proprietary - AEGISVAULT OMEGA-ONE
