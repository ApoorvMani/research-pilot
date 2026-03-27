import type { CSSProperties } from 'react'

interface Props {
  width?: number | string
  height?: number | string
  borderRadius?: number
  style?: CSSProperties
}

export default function Skeleton({ width = '100%', height = 16, borderRadius = 4, style }: Props) {
  return (
    <div style={{
      width, height, borderRadius,
      background: 'var(--border)',
      animation: 'pulse 1.5s ease-in-out infinite',
      ...style,
    }} />
  )
}

/** A block of stacked skeleton lines, useful for list placeholders. */
export function SkeletonList({ rows = 5, rowHeight = 48 }: { rows?: number; rowHeight?: number }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} height={rowHeight} style={{ opacity: 1 - i * 0.12 }} />
      ))}
    </div>
  )
}
