export interface ScreenPoint { id: string; x: number; y: number }
export type Direction = 'nw' | 'n' | 'ne' | 'w' | 'e' | 'sw' | 's' | 'se'

export function partitionPoints<T extends ScreenPoint>(points: T[], width: number, height: number) {
  const visible: T[] = []
  const outside = new Map<Direction, T[]>()
  for (const point of points) {
    const vertical = point.y < 0 ? 'n' : point.y > height ? 's' : ''
    const horizontal = point.x < 0 ? 'w' : point.x > width ? 'e' : ''
    const direction = (vertical + horizontal) as Direction
    if (!direction) {
      visible.push(point)
      continue
    }
    const group = outside.get(direction) ?? []
    group.push(point)
    outside.set(direction, group)
  }
  return { visible, outside }
}

/** Proximity is measured in screen pixels, keeping the original parcel coordinates intact. */
export function clusterPoints<T extends ScreenPoint>(points: T[], radius = 36): T[][] {
  const groups: T[][] = []
  for (const point of points) {
    const group = groups.find(members => Math.hypot(members[0].x - point.x, members[0].y - point.y) <= radius)
    if (group) group.push(point)
    else groups.push([point])
  }
  return groups
}

export const directions = {
  nw: ['↖', '左上方'], n: ['↑', '上方'], ne: ['↗', '右上方'],
  w: ['←', '左方'], e: ['→', '右方'],
  sw: ['↙', '左下方'], s: ['↓', '下方'], se: ['↘', '右下方'],
} satisfies Record<Direction, [string, string]>
