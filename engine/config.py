"""
AEGISVAULT OMEGA-ONE - Configuration
Python 3.13t Free-Threaded Trading Engine
"""

# CPU Core Assignment (Linux sched_setaffinity)
CPU_CORES = {
    'sentinel': 0,   # Risk & OTR monitoring
    'sonar': 1,      # Market entropy / regime detection
    'oracle': 2,     # Signal calculation (WOBI, microstructure)
    'execution': 3,  # Order placement & management
    'monitoring': 4  # WebSocket bridge to dashboard
}

# Shared Memory Configuration
SHARED_MEMORY = {
    'size_mb': 256,
    'ring_buffer_size': 4096,  # Lock-free ring buffer entries
    'kill_switch_offset': 0,   # Byte offset for emergency kill flag
}

# Risk Limits (from client requirements)
RISK_LIMITS = {
    'max_loss_per_trade': 1500.0,
    'max_loss_per_symbol_day': 5000.0,
    'max_daily_drawdown': 10000.0,
    'max_consecutive_losses': 5,
    'max_unknown_reserved_exposure': 10000.0,
    'max_reject_burst_rate': 5.0,
    'max_orders_per_sec': 5,
    'max_cancels_per_sec': 5,
    'max_rolling_otr': 8.0,
}

# Strategy Configuration
STRATEGY_CONFIG = {
    'quote_min_lifetime_ms': 8.0,
    'quote_max_mod_count': 5,
    'quote_min_interupdate_ms': 2.0,
    'top_flicker_veto': 0.75,
    'min_book_integrity': 0.35,
    'max_spread_ticks_default': 6,
    'base_ttl_ms': 1500,
    'max_reprices_per_order': 2,
    'passive_price_offset': 0.0,
    'banded_price_band_pct': 0.003,
    'tiny_partial_threshold_qty': 1,
    'tiny_partial_grace_ms': 250,
    'default_lot_size': 1,
    'min_contract_premium': 40.0,
    'max_contract_premium': 350.0,
    'avoid_ultra_otm_in_gap_risk': True,
}

# Execution Configuration
EXECUTION_CONFIG = {
    'cancel_timeout_ms': 200,  # 200ms cancel logic
    'passive_order_preference': True,
    'controlled_flooding_enabled': True,
    'otr_management_enabled': True,
}

# Latency Measurement
LATENCY_CONFIG = {
    'measurement_enabled': True,
    'histogram_bins': 100,
    'log_interval_sec': 10,
    'target_signal_latency_us': 500,
    'target_order_latency_us': 1000,
    'target_ipc_latency_us': 100,
}

# Dashboard Configuration
DASHBOARD_CONFIG = {
    'websocket_host': '0.0.0.0',
    'websocket_port': 8765,
    'update_interval_ms': 50,
    'sentinel_rtt_threshold_ms': 20,  # Lockdown threshold
}

# DhanHQ Broker Configuration
BROKER_CONFIG = {
    'api_key': '',  # Set via environment variable
    'access_token': '',  # Set via environment variable
    'client_id': '',  # Set via environment variable
    'base_url': 'https://api.dhan.co',
    'websocket_url': 'wss://api-feed.dhan.co',
}

# Logging Configuration
LOGGING_CONFIG = {
    'level': 'INFO',
    'latency_log_path': 'logs/latency_histogram.log',
    'trade_log_path': 'logs/trades.log',
    'error_log_path': 'logs/errors.log',
    'journal_path': 'logs/wal_journal.log',
}

# Deployment Configuration
DEPLOYMENT_CONFIG = {
    'environment': 'production',  # 'development' | 'staging' | 'production'
    'docker_enabled': True,
    'gcp_project_id': '',  # Set for Google Cloud deployment
    'gcp_region': 'asia-south1',  # Mumbai region for low latency
}
