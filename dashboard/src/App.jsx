import { useState, useEffect, useRef } from 'react'
import SentinelPanel from './components/SentinelPanel'
import SonarPanel from './components/SonarPanel'
import OraclePanel from './components/OraclePanel'
import ExecutionPanel from './components/ExecutionPanel'

const WS_URL = import.meta.env.VITE_WS_URL || 'ws://localhost:8765'

function App() {
  const [connected, setConnected] = useState(false)
  const [state, setState] = useState({
    sentinel: {
      rtt_us: 0,
      cpu_percent: 0,
      emergency_status: 'GREEN',
      otr: 0
    },
    sonar: {
      regime: 'STANDBY',
      entropy_score: 0
    },
    oracle: {
      signal_count: 0,
      wobi: 0,
      liquidity_score: 0,
      last_signal: null
    },
    execution: {
      order_count: 0,
      fill_count: 0,
      cancel_count: 0,
      fill_rate: 0,
      otr: 0
    },
    kill_switch_active: false
  })
  
  const wsRef = useRef(null)
  const reconnectTimeoutRef = useRef(null)
  
  const connectWebSocket = () => {
    try {
      const ws = new WebSocket(WS_URL)
      
      ws.onopen = () => {
        console.log('[Dashboard] WebSocket connected')
        setConnected(true)
      }
      
      ws.onmessage = (event) => {
        try {
          const message = JSON.parse(event.data)
          
          if (message.type === 'initial_state' || message.type === 'state_update') {
            setState(message.data)
          } else if (message.type === 'kill_switch_activated') {
            console.log('[Dashboard] Kill switch activated')
          }
        } catch (error) {
          console.error('[Dashboard] Error parsing message:', error)
        }
      }
      
      ws.onerror = (error) => {
        console.error('[Dashboard] WebSocket error:', error)
      }
      
      ws.onclose = () => {
        console.log('[Dashboard] WebSocket disconnected')
        setConnected(false)
        
        // Attempt reconnection after 3 seconds
        reconnectTimeoutRef.current = setTimeout(() => {
          console.log('[Dashboard] Attempting to reconnect...')
          connectWebSocket()
        }, 3000)
      }
      
      wsRef.current = ws
    } catch (error) {
      console.error('[Dashboard] Error connecting to WebSocket:', error)
    }
  }
  
  useEffect(() => {
    connectWebSocket()
    
    return () => {
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current)
      }
      if (wsRef.current) {
        wsRef.current.close()
      }
    }
  }, [])
  
  const handleKillSwitch = () => {
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
      alert('Not connected to trading engine')
      return
    }
    
    const confirmed = window.confirm(
      'EMERGENCY STOP\n\n' +
      'This will immediately halt all trading activity.\n' +
      'All open orders will be canceled.\n\n' +
      'Are you sure you want to activate the kill switch?'
    )
    
    if (confirmed) {
      wsRef.current.send(JSON.stringify({
        type: 'kill_switch',
        action: 'activate'
      }))
      console.log('[Dashboard] Kill switch activated')
    }
  }
  
  return (
    <div className="dashboard">
      <div className="header">
        <div>
          <h1>AEGISVAULT OMEGA-ONE</h1>
          <div className="connection-status">
            <div className={`connection-dot ${connected ? '' : 'disconnected'}`}></div>
            <span>{connected ? 'Connected' : 'Disconnected'}</span>
          </div>
        </div>
        <button 
          className={`kill-switch ${state.kill_switch_active ? 'active' : ''}`}
          onClick={handleKillSwitch}
          disabled={state.kill_switch_active || !connected}
        >
          {state.kill_switch_active ? 'SYSTEM HALTED' : 'EMERGENCY STOP'}
        </button>
      </div>
      
      <SentinelPanel data={state.sentinel} />
      <SonarPanel data={state.sonar} />
      <OraclePanel data={state.oracle} />
      <ExecutionPanel data={state.execution} />
    </div>
  )
}

export default App
