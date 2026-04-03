function ExecutionPanel({ data }) {
  return (
    <div className="panel">
      <div className="panel-header">
        <div className="panel-title">EXECUTION</div>
        <div className="status-badge status-green">
          OTR: {data.otr.toFixed(2)}
        </div>
      </div>
      
      <div className="grid-2x2">
        <div className="metric">
          <div className="metric-label">Orders</div>
          <div className="metric-value">
            {data.order_count}
          </div>
        </div>
        
        <div className="metric">
          <div className="metric-label">Fills</div>
          <div className="metric-value">
            {data.fill_count}
          </div>
        </div>
        
        <div className="metric">
          <div className="metric-label">Fill Rate</div>
          <div className="metric-value">
            {(data.fill_rate * 100).toFixed(1)}
            <span className="metric-unit">%</span>
          </div>
        </div>
        
        <div className="metric">
          <div className="metric-label">Cancels</div>
          <div className="metric-value">
            {data.cancel_count}
          </div>
        </div>
      </div>
    </div>
  )
}

export default ExecutionPanel
