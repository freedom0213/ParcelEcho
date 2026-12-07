export interface AssistantActivity {
  id: number
  label: string
  status: 'running' | 'done' | 'failed'
}

export interface LookupOrder { number: string; product: string }
export interface LookupScan { occurred_at: string; location: string; status: string; description: string }
export interface LookupParcel extends LookupOrder { tracking_number: string; status: string; scans: LookupScan[] }
export interface LookupSignature {
  order_number: string
  scan: LookupScan
  evidence: string[]
  pending?: string | null
  station_scan?: boolean | null
  station_intake?: boolean | null
  pickup_record?: boolean | null
  door_proof?: boolean | null
}

interface QueryContext { default_order: LookupOrder | null; queried_orders: LookupOrder[] }
interface HandoffPreview { order: LookupOrder; tracking_number: string; issue_type: string; summary: string }

export interface AssistantReply {
  answer: string
  tools: string[]
  investigation_id: string
  handoff_order: string | null
  sources?: { title: string; document_id: number }[]
  orders?: LookupOrder[]
  parcels?: LookupParcel[]
  signatures?: LookupSignature[]
  activity?: AssistantActivity[]
  query_context?: QueryContext | null
  handoff_preview?: HandoffPreview | null
}

export function orderMismatch(reply?: AssistantReply) {
  const context = reply?.query_context
  const linked = context?.default_order
  return linked && context.queried_orders.some(order => order.number !== linked.number)
    ? { linked, queried: context.queried_orders, includesDefault: context.queried_orders.some(order => order.number === linked.number) }
    : null
}
