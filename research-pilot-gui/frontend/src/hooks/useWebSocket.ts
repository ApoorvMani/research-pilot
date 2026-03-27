import { useEffect, useRef, useState, useCallback } from 'react'
import type { StreamMessage } from '../lib/types'

export function useWebSocket() {
  const ws = useRef<WebSocket | null>(null)
  const [connected, setConnected] = useState(false)
  const [messages, setMessages] = useState<StreamMessage[]>([])
  const [streaming, setStreaming] = useState(false)

  useEffect(() => {
    const connect = () => {
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
      const socket = new WebSocket(`${proto}//${window.location.host}/ws`)
      socket.onopen = () => setConnected(true)
      socket.onclose = () => {
        setConnected(false)
        setTimeout(connect, 2000)
      }
      socket.onmessage = (e) => {
        const msg: StreamMessage = JSON.parse(e.data)
        if (msg.type === 'done') setStreaming(false)
        setMessages((prev) => [...prev, msg])
      }
      ws.current = socket
    }
    connect()
    return () => ws.current?.close()
  }, [])

  const send = useCallback((payload: object) => {
    if (ws.current?.readyState === WebSocket.OPEN) {
      setMessages([])
      setStreaming(true)
      ws.current.send(JSON.stringify(payload))
    }
  }, [])

  const clearMessages = useCallback(() => setMessages([]), [])

  return { connected, messages, streaming, send, clearMessages }
}
