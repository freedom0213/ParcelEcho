import { account, ApiError } from './client'
import type { AssistantActivity } from './assistantBusiness'

type StreamEvent<T> =
  | { type: 'delta'; text: string }
  | { type: 'reset' }
  | { type: 'activity'; activity: AssistantActivity }
  | { type: 'done'; reply: T; revision: number; title?: string }
  | { type: 'error'; message: string }

export async function streamConversation<T>(
  id: number,
  message: string,
  revision: number,
  receive: (text: string | null) => void,
  receiveActivity: (activity: AssistantActivity) => void,
) {
  const response = await fetch('/api/assistant/conversations/' + id + '/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
    body: JSON.stringify({ message, revision }),
  })
  if (response.status === 401) {
    account.value = null
    window.location.replace('/login')
  }
  if (!response.ok || !response.body) {
    const payload = await response.json().catch(() => ({}))
    throw new ApiError(response.status, typeof payload.detail === 'string' ? payload.detail : '发送失败，请重试')
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let separator = buffer.indexOf('\n\n')
      while (separator >= 0) {
        const frame = buffer.slice(0, separator)
        buffer = buffer.slice(separator + 2)
        separator = buffer.indexOf('\n\n')
        if (!frame.startsWith('data: ')) continue
        const event = JSON.parse(frame.slice(6)) as StreamEvent<T>
        if (event.type === 'delta') receive(event.text)
        else if (event.type === 'reset') receive(null)
        else if (event.type === 'activity') receiveActivity(event.activity)
        else if (event.type === 'done') return event
        else if (event.type === 'error') throw new Error(event.message)
      }
    }
    throw new Error('回复连接已中断，请刷新会话或重试')
  } finally {
    await reader.cancel().catch(() => {})
  }
}
