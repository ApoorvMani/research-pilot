import { useRef, useState, useEffect } from 'react'
import * as d3 from 'd3'

interface GraphNode { paper_id: string; title: string; year: number; role: string }
interface GraphEdge { source: string; target: string; weight: number; edge_type: string }
interface PaperGraph { nodes: GraphNode[]; edges: GraphEdge[]; most_similar: string; isolated: string[] }
interface Props { data: PaperGraph }

type SimNode = GraphNode & d3.SimulationNodeDatum
type SimLink = Omit<GraphEdge, 'source' | 'target'> & d3.SimulationLinkDatum<SimNode>

const SVG_HEIGHT = 480

export default function PaperGraphViz({ data }: Props) {
  const svgRef = useRef<SVGSVGElement>(null)
  const containerRef = useRef<HTMLDivElement>(null)
  const simRef = useRef<d3.Simulation<SimNode, SimLink> | null>(null)
  const zoomRef = useRef<d3.ZoomBehavior<SVGSVGElement, unknown> | null>(null)
  const [svgWidth, setSvgWidth] = useState(800)
  const [selectedNode, setSelectedNode] = useState<SimNode | null>(null)
  const [cardPos, setCardPos] = useState<{ x: number; y: number } | null>(null)
  const [hoveredEdge, setHoveredEdge] = useState<{ edge: SimLink; x: number; y: number } | null>(null)

  // ResizeObserver — keep svgWidth in sync with container
  useEffect(() => {
    if (!containerRef.current) return
    const ro = new ResizeObserver(entries => {
      setSvgWidth(entries[0].contentRect.width || 800)
    })
    ro.observe(containerRef.current)
    return () => ro.disconnect()
  }, [])

  // D3 effect — re-runs whenever data or width changes
  useEffect(() => {
    simRef.current?.stop()
    const svg = d3.select(svgRef.current!)
    svg.selectAll('*').remove()
    setSelectedNode(null)
    setCardPos(null)
    setHoveredEdge(null)

    if (!data.nodes.length) return

    // Clone data so D3 can mutate x/y without touching props
    const nodes: SimNode[] = data.nodes.map(n => ({ ...n }))
    const links: SimLink[] = data.edges.map(e => ({ ...e }))

    // Background rect
    svg.append('rect')
      .attr('width', '100%')
      .attr('height', SVG_HEIGHT)
      .attr('fill', 'var(--surface)')

    // Glow filter for target node
    const defs = svg.append('defs')
    const filter = defs.append('filter').attr('id', 'glow')
    filter.append('feGaussianBlur').attr('stdDeviation', '4').attr('result', 'coloredBlur')
    const feMerge = filter.append('feMerge')
    feMerge.append('feMergeNode').attr('in', 'coloredBlur')
    feMerge.append('feMergeNode').attr('in', 'SourceGraphic')

    // Zoom container — all data lives here
    const zoomGroup = svg.append('g').attr('class', 'zoom-group')

    // Zoom behaviour
    const zoom = d3.zoom<SVGSVGElement, unknown>()
      .scaleExtent([0.3, 3])
      .on('zoom', e => zoomGroup.attr('transform', e.transform.toString()))
    svg.call(zoom)
    zoomRef.current = zoom

    // Links
    const linkSel = zoomGroup.append('g').attr('class', 'links')
      .selectAll<SVGLineElement, SimLink>('line')
      .data(links)
      .enter().append('line')
      .attr('stroke', d => d3.interpolateRgb('#1e293b', '#818cf8')(d.weight))
      .attr('stroke-width', d => 1 + d.weight * 3)
      .attr('stroke-opacity', 0.7)
      .style('cursor', 'pointer')
      .on('mouseenter', function(event: MouseEvent, d: SimLink) {
        const rect = svgRef.current!.getBoundingClientRect()
        setHoveredEdge({ edge: d, x: event.clientX - rect.left, y: event.clientY - rect.top })
      })
      .on('mouseleave', () => setHoveredEdge(null))

    // Node groups
    const nodeSel = zoomGroup.append('g').attr('class', 'nodes')
      .selectAll<SVGGElement, SimNode>('g')
      .data(nodes)
      .enter().append('g')
      .style('cursor', 'pointer')

    // Glow ring for target
    nodeSel.filter(d => d.role === 'target')
      .append('circle')
      .attr('r', 38)
      .attr('fill', 'none')
      .attr('stroke', '#6366f1')
      .attr('stroke-width', 2)
      .attr('filter', 'url(#glow)')

    // Main circle
    nodeSel.append('circle')
      .attr('r', d => {
        if (d.role === 'target') return 28
        if (d.paper_id === data.most_similar) return 22
        return 18
      })
      .attr('fill', d => {
        if (d.role === 'target') return '#6366f1'
        if (d.paper_id === data.most_similar) return '#f59e0b'
        return '#334155'
      })
      .attr('stroke', '#1e293b')
      .attr('stroke-width', 1.5)

    // Label
    nodeSel.append('text')
      .text(d => d.title.length > 20 ? d.title.slice(0, 20) + '…' : d.title)
      .attr('dy', d => {
        if (d.role === 'target') return 46
        if (d.paper_id === data.most_similar) return 38
        return 32
      })
      .attr('text-anchor', 'middle')
      .attr('font-size', 10)
      .attr('fill', '#94a3b8')
      .style('pointer-events', 'none')
      .style('user-select', 'none')

    // Click handler — open info card
    nodeSel.on('click', function(event: MouseEvent, d: SimNode) {
      event.stopPropagation()
      const rect = svgRef.current!.getBoundingClientRect()
      setSelectedNode(d)
      setCardPos({ x: event.clientX - rect.left, y: event.clientY - rect.top })
    })

    // Dismiss card on background click
    svg.on('click', () => { setSelectedNode(null); setCardPos(null) })

    // Drag
    nodeSel.call(
      d3.drag<SVGGElement, SimNode>()
        .on('start', (event, d) => {
          if (!event.active) sim.alphaTarget(0.3).restart()
          d.fx = d.x
          d.fy = d.y
        })
        .on('drag', (event, d) => {
          d.fx = event.x
          d.fy = event.y
        })
        .on('end', (event, d) => {
          if (!event.active) sim.alphaTarget(0)
          d.fx = null
          d.fy = null
        })
    )

    // Simulation
    const sim = d3.forceSimulation<SimNode>(nodes)
      .force('link', d3.forceLink<SimNode, SimLink>(links)
        .id(d => d.paper_id)
        .distance(d => 60 + (1 - (d as SimLink).weight) * 240)
        .strength(0.8))
      .force('charge', d3.forceManyBody<SimNode>().strength(-400))
      .force('center', d3.forceCenter(svgWidth / 2, SVG_HEIGHT / 2))
      .force('collision', d3.forceCollide<SimNode>()
        .radius(d => d.role === 'target' ? 50 : d.paper_id === data.most_similar ? 40 : 30))
      .on('tick', () => {
        linkSel
          .attr('x1', d => (d.source as SimNode).x ?? 0)
          .attr('y1', d => (d.source as SimNode).y ?? 0)
          .attr('x2', d => (d.target as SimNode).x ?? 0)
          .attr('y2', d => (d.target as SimNode).y ?? 0)
        nodeSel.attr('transform', d => `translate(${d.x ?? 0},${d.y ?? 0})`)
      })
    simRef.current = sim

    // Legend — appended to svg directly (does not zoom/pan)
    const legend = svg.append('g')
      .attr('transform', `translate(16, ${SVG_HEIGHT - 90})`)

    const legendItems = [
      { color: '#6366f1', label: 'Target paper' },
      { color: '#f59e0b', label: 'Most similar' },
      { color: '#334155', label: 'Similar papers' },
    ]
    legendItems.forEach((item, i) => {
      const row = legend.append('g').attr('transform', `translate(0, ${i * 22})`)
      row.append('circle').attr('r', 7).attr('fill', item.color).attr('cx', 7).attr('cy', 0)
      row.append('text')
        .text(item.label)
        .attr('x', 18)
        .attr('dy', '0.35em')
        .attr('font-size', 11)
        .attr('fill', '#94a3b8')
    })

    return () => {
      simRef.current?.stop()
      simRef.current = null
    }
  }, [data, svgWidth])

  const isolatedNodes = data.nodes.filter(n => data.isolated.includes(n.paper_id))

  return (
    <div ref={containerRef} style={{ position: 'relative', width: '100%' }}>
      {/* Reset zoom button */}
      <button
        onClick={() => {
          if (svgRef.current && zoomRef.current) {
            d3.select(svgRef.current).transition().duration(400)
              .call(zoomRef.current.transform, d3.zoomIdentity)
          }
        }}
        style={{
          position: 'absolute',
          top: 8,
          right: 8,
          zIndex: 10,
          padding: '4px 10px',
          borderRadius: 6,
          border: '1px solid var(--border)',
          background: 'var(--background)',
          color: 'var(--text-secondary)',
          fontSize: 11,
          cursor: 'pointer',
        }}
      >
        Reset zoom
      </button>

      <svg
        ref={svgRef}
        style={{ display: 'block', width: '100%', height: SVG_HEIGHT }}
      />

      {/* Node info card */}
      {selectedNode && cardPos && (
        <div
          style={{
            position: 'absolute',
            left: Math.min(cardPos.x + 12, svgWidth - 220),
            top: cardPos.y + 12,
            width: 210,
            background: 'var(--background)',
            border: '1px solid var(--border)',
            borderRadius: 8,
            padding: 12,
            fontSize: 12,
            zIndex: 20,
            boxShadow: '0 4px 16px rgba(0,0,0,0.3)',
            pointerEvents: 'none',
          }}
        >
          <div style={{ fontWeight: 600, marginBottom: 6, color: 'var(--text)', lineHeight: 1.4 }}>
            {selectedNode.title}
          </div>
          <div style={{ color: 'var(--text-secondary)', marginBottom: 4 }}>Year: {selectedNode.year}</div>
          <div style={{ color: 'var(--text-secondary)' }}>
            Role: <span style={{
              padding: '1px 6px',
              borderRadius: 4,
              background: selectedNode.role === 'target' ? '#6366f1' : selectedNode.paper_id === data.most_similar ? '#f59e0b' : 'var(--border)',
              color: selectedNode.role === 'target' || selectedNode.paper_id === data.most_similar ? '#fff' : 'var(--text)',
              fontSize: 11,
            }}>{selectedNode.role === 'target' ? 'Target' : selectedNode.paper_id === data.most_similar ? 'Most similar' : 'Similar'}</span>
          </div>
        </div>
      )}

      {/* Edge tooltip */}
      {hoveredEdge && (
        <div
          style={{
            position: 'absolute',
            left: Math.min(hoveredEdge.x + 12, svgWidth - 180),
            top: hoveredEdge.y - 40,
            background: 'var(--background)',
            border: '1px solid var(--border)',
            borderRadius: 6,
            padding: '6px 10px',
            fontSize: 11,
            zIndex: 20,
            boxShadow: '0 2px 8px rgba(0,0,0,0.3)',
            pointerEvents: 'none',
          }}
        >
          <div style={{ color: 'var(--text)', fontWeight: 500 }}>
            Similarity: {Math.round(hoveredEdge.edge.weight * 100)}%
          </div>
          <div style={{ color: 'var(--text-secondary)' }}>
            {hoveredEdge.edge.edge_type.replace(/_/g, ' ')}
          </div>
        </div>
      )}

      {/* Isolated papers pills */}
      {isolatedNodes.length > 0 && (
        <div style={{ marginTop: 12 }}>
          <p style={{ fontSize: 12, color: 'var(--text-secondary)', marginBottom: 6 }}>
            Papers with no shared concepts (truly distinct work):
          </p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            {isolatedNodes.map(n => (
              <span
                key={n.paper_id}
                style={{
                  padding: '3px 10px',
                  borderRadius: 12,
                  background: 'var(--border)',
                  fontSize: 11,
                  color: 'var(--text-secondary)',
                }}
              >
                {n.title.slice(0, 40)}{n.title.length > 40 ? '…' : ''} ({n.year})
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
