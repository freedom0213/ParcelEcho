export const deliveryStages = ['已揽收', '运输中', '派送中', '待取件', '已签收'] as const
const exceptions = new Set(['异常', '运输异常', '派送异常', '退回中', '已退回'])

export function shipmentTone(status: string) {
  if (status === '已签收') return 'green'
  if (status === '驿站代收' || status === '待取件') return 'violet'
  if (exceptions.has(status)) return 'orange'
  if (deliveryStages.some(stage => stage === status)) return 'blue'
  return 'neutral'
}
