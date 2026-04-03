function OraclePanel({ data }) {
  return (
    <div className="panel">
      <div className="panel-header">
        <div className="panel-title">ORACLE</div>
        <div className="status-badge status-green">
          {data.signal_count} Signals
        </div>
      </div>
      
      <div className="grid-2x2">
        <div className="metric">
          <div className="metric-label">WOBI</div>
          <div className="metric-value">
            {data.wobi.toFixed(3)}
          </div>
        </div>
        
        <div className="metric">
          <div className="metric-label">Liquidity Score</div>
          <div className="metric-value">
            {data.liquidity_score.toFixed(3)}
          </div>
        </div>
      </div>
      
      {data.last_signal && (
        <div style={{ marginTop: '20px', padding: '15px', background: '#0a0e27', borderRadius: '8px' }}>
          <div style={{ fontSize: '12px', color: '#888', marginBottom: '10px' }}>
            Last Signal
          </div>
          <div style={{ fontSize: '14px', color: '#00d4ff' }}>
            {data.last_signal.direction} {data.last_signal.symbol}
          </div>
          <div style={{ fontSize: '12px', color: '#888', marginTop: '5px' }}>
            Confidence: {(data.last_signal.confidence * 100).toFixed(1)}%
          </div>
        </div>
      )}
    </div>
  )
}

export default OraclePanel
