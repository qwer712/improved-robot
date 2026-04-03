import { useEffect, useRef } from 'react'

function SentinelPanel({ data }) {
  const canvasRef = useRef(null)
  const rttHistoryRef = useRef([])
  
  useEffect(() => {
    // Add RTT to history
    rttHistoryRef.current.push(data.rtt_us)
    if (rttHistoryRef.current.length > 100) {
      rttHistoryRef.current.shift()
    }
    
    // Draw RTT graph
    const canvas = canvasRef.current
    if (!canvas) return
    
    const ctx = canvas.getContext('2d')
    const width = canvas.width
    const height = canvas.height
    
    // Clear canvas
    ctx.fillStyle = '#0a0e27'
    ctx.fillRect(0, 0, width, height)
    
    // Draw grid
    ctx.strokeStyle = '#2d3561'
    ctx.lineWidth = 1
    for (let i = 0; i <= 5; i++) {
      const y = (height / 5) * i
      ctx.beginPath()
      ctx.moveTo(0, y)
      ctx.lineTo(width, y)
      ctx.stroke()
    }
    
    // Draw RTT line
    if (rttHistoryRef.current.length > 1) {
      const maxRtt = Math.max(...rttHistoryRef.current, 20000) // Min 20ms scale
      
      ctx.strokeStyle = '#00d4ff'
      ctx.lineWidth = 2
      ctx.beginPath()
      
      rttHistoryRef.current.forEach((rtt, i) => {
        const x = (width / 100) * i
        const y = height - (rtt / maxRtt) * height
        
        if (i === 0) {
          ctx.moveTo(x, y)
        } else {
          ctx.lineTo(x, y)
        }
      })
      
      ctx.stroke()
      
      // Draw threshold line (20ms)
      ctx.strokeStyle = '#ff3b3b'
      ctx.lineWidth = 1
      ctx.setLineDash([5, 5])
      const thresholdY = height - (20000 / maxRtt) * height
      ctx.beginPath()
      ctx.moveTo(0, thresholdY)
      ctx.lineTo(width, thresholdY)
      ctx.stroke()
      ctx.setLineDash([])
    }
  }, [data])
  
  const getStatusClass = (status) => {
    switch (status) {
      case 'GREEN': return 'status-green'
      case 'DEGRADED': return 'status-yellow'
      case 'LOCKDOWN': return 'status-red'
      default: return 'status-green'
    }
  }
  
  return (
    <div className="panel">
      <div className="panel-header">
        <div className="panel-title">SENTINEL</div>
        <div className={`status-badge ${getStatusClass(data.emergency_status)}`}>
          {data.emergency_status}
        </div>
      </div>
      
      <div className="grid-2x2">
        <div className="metric">
          <div className="metric-label">RTT (Round-Trip Time)</div>
          <div className="metric-value">
            {(data.rtt_us / 1000).toFixed(2)}
            <span className="metric-unit">ms</span>
          </div>
        </div>
        
        <div className="metric">
          <div className="metric-label">CPU Usage</div>
          <div className="metric-value">
            {data.cpu_percent.toFixed(1)}
            <span className="metric-unit">%</span>
          </div>
        </div>
      </div>
      
      <div className="chart-container">
        <canvas ref={canvasRef} width={600} height={200}></canvas>
      </div>
    </div>
  )
}

export default SentinelPanel
