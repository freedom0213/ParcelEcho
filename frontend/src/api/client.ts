import { ref } from 'vue'

export interface User { username: string; display_name: string; role: 'buyer' | 'support' }
export interface Order { number: string; product: string; ordered_on: string; total_cents: number; status: string }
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
}
export interface TrackingView { order: Detail; events: TrackingEvent[] }
export interface Ticket { id: number; order_number: string; status: string }
export const account = ref<User | null>(null)

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

/** API 使用同源登录 Cookie，服务端负责判断实际访问权限。 */
export async function api<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch('/api' + path, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}))
    if (response.status === 401 && path !== '/auth/login') {
      account.value = null
      if (path !== '/auth/me') window.location.replace('/login')
    }
    throw new ApiError(response.status, typeof payload.detail === 'string' ? payload.detail : '请求失败，请重试')
  }
  return response.status === 204 ? undefined as T : response.json()
}

export function home(user: User) { return user.role === 'buyer' ? '/buyer/home' : '/manage/tickets' }
export function money(cents: number) { return '¥' + (cents / 100).toFixed(2) }
