import { ref } from 'vue'

export interface User {
  username: string
  display_name: string
  role: 'buyer' | 'support' | 'admin'
  must_change_password?: boolean
  can_manage_configuration?: boolean
}
export interface Order { number: string; product: string; ordered_on: string; total_cents: number; status: string; tracking_number?: string }
export interface Detail extends Order { specification: string; quantity: number; carrier: string; tracking_number: string }
export interface TrackingEvent {
  sequence: number
  occurred_at: string
  status: string
  location: string
  source: string
  description: string
  map_x: number | null
  map_y: number | null
  coordinates: [number, number] | null
}
export interface DemoDelivery {
  origin: string
  destination: string
  origin_coordinates: [number, number]
  destination_coordinates: [number, number]
  destination_is_approximate: boolean
}
export interface TrackingView {
  order: Detail
  events: TrackingEvent[]
  delivery?: DemoDelivery | null
  delivery_mode?: 'station' | 'door' | 'unknown'
  remaining_nodes?: { location: string; coordinates: [number, number] }[]
}
export interface Ticket { id: number; order_number: string; status: string }
export type TicketPriority = '高' | '普通' | '低'
export interface TicketStaff { id: number; display_name: string }
export interface TicketAccess {
  assignee: TicketStaff | null
  priority: TicketPriority
  can_claim: boolean
  can_assign: boolean
  can_process: boolean
}
export interface TicketAssignment {
  id: number
  previous_assignee: TicketStaff | null
  assignee: TicketStaff
  actor: TicketStaff
  action: 'claim' | 'assign' | 'transfer'
  reason: string
  occurred_at: string
}
export interface SupportTicketSummary extends Ticket, TicketAccess {
  title: string
  issue_type: string
  reopen_pending: boolean
  latest_event_kind: string | null
  latest_event_at: string | null
  latest_event_id: number | null
  pending_follow_up_count: number
}
export interface TicketQueueRow extends SupportTicketSummary {
  tracking_number: string | null
  source: 'buyer' | 'assistant' | 'legacy'
  investigation: 'none' | 'recorded' | 'failed' | null
  created_at: string | null
  updated_at: string | null
  latest_reply_at: string | null
}
export interface TicketQueuePage {
  items: TicketQueueRow[]
  total: number
  page: number
  page_size: number
}
export interface TicketWorkbench {
  counts: Record<'claim' | 'active' | 'follow_up' | 'attention' | 'feedback' | 'waiting'
    | 'resolved_today' | 'mine_active', number>
  attention: TicketQueueRow[]
  follow_ups: TicketQueueRow[]
  recent_assignments: {
    ticket_id: number
    title: string
    assignee: string
    action: 'assign' | 'transfer'
    occurred_at: string
  }[]
}
export interface TicketEvent {
  id: number; kind: string; text: string; occurred_at: string
  outcome?: string | null; source_report_id?: number | null
}
export interface BuyerTicket extends Ticket { events: TicketEvent[] }
export type SupportReplyAction = 'reply' | 'progress' | 'complete' | 'close'
export interface StaffReplyDraftContent {
  text: string
  reply_action: SupportReplyAction
  report_id: number | null
  evidence_version: string
}
export interface StaffReplyDraft extends StaffReplyDraftContent {
  revision: string
  updated_at: string
}
export interface BuyerTicketSummary extends Ticket {
  product: string
  tracking_number: string
  parcel_id?: number | null
  title: string
  created_at: string | null
  unread_reply: boolean
  updated_at: string | null
  latest_reply: string | null
}
export interface BuyerTicketDetail extends BuyerTicketSummary {
  events: TicketEvent[]
  submitted_question: string | null
  issue_type: string
  source: string | null
  shipment_status: string
  reopen_pending: boolean
}
export interface TicketNotification { ticket_id: number; event_id: number; kind: string; title: string; occurred_at: string; unread: boolean }
export interface VerificationTask {
  id: number
  text: string
  due_at: string | null
  result: string | null
  completed_at: string | null
  completed_by: TicketStaff | null
  disposition: TicketEvent | null
  disposition_by: TicketStaff | null
}

export interface VerificationRecord {
  note_id: number
  recorded_by: TicketStaff
  verified_at: string
  reference: string
  tasks: VerificationTask[]
}

export interface ReplyPublication {
  event_id: number
  published_by: TicketStaff
  published_at: string
  text: string
  action: SupportReplyAction
  status_after: string
}

export interface SupportTicket extends BuyerTicket, TicketAccess {
  title: string
  issue_type: string
  reopen_pending: boolean
  evidence_version: string
  pending_follow_up_ids: number[]
  verification_records: VerificationRecord[]
  reply_publications: ReplyPublication[]
  publication_receipt: ReplyPublication | null
  investigation_id: string | null
  question: string | null
  tracking_number: string | null
  parcel_id?: number | null
  assignments: TicketAssignment[]
  evidence: {
    运单号: string
    签收?: Pick<TrackingEvent, 'sequence' | 'status' | 'location' | 'occurred_at'>
    凭证?: { 材料编号: string; 说明: string }[]
    待核实: string
  } | null
}

export interface SupportOrderRow {
  number: string
  product: string
  buyer_label: string
  ordered_on: string
  status: string
  tracking_number: string | null
  package_count: number
  ticket_count: number
  has_exception: boolean
}

export interface SupportOrderPage {
  items: SupportOrderRow[]
  total: number
  page: number
  page_size: number
}

export interface SupportOrderDetail extends SupportOrderRow {
  specification: string
  quantity: number
  total_cents: number
  packages: (ParcelChoice & { last_scan_at: string | null })[]
  tickets: { id: number; title: string; status: string }[]
}

export interface ParcelChoice {
  id: number
  tracking_number: string
  carrier: string
  status: string
}

export interface SupportParcelRow extends ParcelChoice {
  order_number: string
  buyer_label: string
  last_scan_at: string | null
  last_location: string | null
  ticket_count: number
  alerts: string[]
}

export interface SupportParcelPage {
  items: SupportParcelRow[]
  total: number
  page: number
  page_size: number
}

export interface SupportParcelDetail extends SupportParcelRow {
  events: TrackingEvent[]
  evidence: { id: string; kind: string; location: string; summary: string;
    scan_sequence: number; scan_at: string; source: string }[]
  tickets: { id: number; title: string; status: string }[]
}
export function ticketTime(value: string) {
  return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' })
}
export const account = ref<User | null>(null)
export const buyerTicketNotificationVersion = ref(0)

export class ApiError extends Error {
  constructor(public status: number, message: string, public code?: string) { super(message) }
}

/** API 使用同源登录 Cookie，服务端负责判断实际访问权限。 */
export async function api<T>(path: string, body?: unknown, method = body === undefined ? 'GET' : 'POST',
  options?: Pick<RequestInit, 'keepalive'>): Promise<T> {
  const response = await fetch('/api' + path, body === undefined ? { method, ...options }
    : body instanceof FormData ? { method, body, ...options } : {
    method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), ...options,
  })
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}))
    if (response.status === 401 && path !== '/auth/login') {
      account.value = null
      if (path !== '/auth/me') window.location.replace(
        window.location.pathname.startsWith('/manage/') ? '/manage/login' : '/login',
      )
    }
    const detail = payload.detail
    const message = typeof detail === 'string' ? detail : detail?.message
    throw new ApiError(response.status, typeof message === 'string' ? message : '请求失败，请重试', detail?.code)
  }
  return response.status === 204 ? undefined as T : response.json()
}

export function home(user: User) {
  if (user.role === 'buyer') return '/buyer/home'
  return user.must_change_password ? '/manage/password' : '/manage/home'
}
export function money(cents: number) { return '¥' + (cents / 100).toFixed(2) }
