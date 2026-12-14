import { api } from '../../api/client'
import type { Source } from './knowledge'

interface Step { agent: string; tool: string; status: string; evidence: string; elapsed_ms?: number }
export interface RunContext {
  prompt_key: string; prompt_version: number; ticket_id: number | null
  knowledge_status: 'matched' | 'no_match' | 'not_run' | 'unavailable'
  knowledge_elapsed_ms: number; sources: Source[]
}
export interface Run { number: string; order_number: string | null; started_at: string; status: string; elapsed_ms: number; steps: Step[]; context?: RunContext | null }
export const retrievalStatus = { matched: '已命中', no_match: '未命中', not_run: '未执行', unavailable: '检索暂不可用' }
export interface Overview { model: string; graph_limit: number; configured: boolean; agents: string[]; tools: string[]; runs: Run[] }

const labels: Record<string, string> = {
  list_my_orders: '列出订单', query_tracking: '查看物流', investigate_signature: '发起签收调查',
  read_signature: '读取签收扫描', read_station_records: '补查驿站记录',
  read_delivery_proof: '补查签收凭证', assess_signature: '整理调查结论并返回主 Agent',
  read_station_feedback: '读取最近驿站反馈',
  reuse_signature_investigation: '复用签收调查证据',
  search_ticket_knowledge: '检索工单处理资料', search_logistics_faq: '检索公开物流资料',
  answer_ready: '生成回复',
}

export function toolLabel(tool: string) {
  return labels[tool] || tool
}

export function readInvestigations(number = '') {
  return api<Overview>('/support/assistant' + (number.trim() ? '?number=' + encodeURIComponent(number.trim()) : ''))
}

export function recordedReport(run: Run) {
  if (run.steps.some(step => step.agent === '客服签收调查')) {
    return run.status === '完成' ? run.number : undefined
  }
  const reuse = run.steps.find(step => step.tool === 'reuse_signature_investigation' && step.status === '成功')
  return reuse?.evidence.match(/^使用签收调查 ([a-f0-9]{32}) 的原始证据$/i)?.[1]
}

export function runScene(run: Run) {
  if (run.steps.some(step => step.agent === '客服签收调查')) return '客服签收调查'
  if (run.context?.prompt_key === 'support_ticket_draft') return '客服工单草稿'
  if (run.context?.prompt_key === 'buyer_logistics_reply') return '买家物流问答'
  return '历史运行'
}
