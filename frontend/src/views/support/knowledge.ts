import { computed, ref } from 'vue'
import { account } from '../../api/client'

export const canManage = computed(() => account.value?.can_manage_configuration === true)
export const documents = '/support/knowledge/documents'
export const library = '/manage/knowledge/documents'
export const prompts = '/support/prompts'
export type Audience = 'support_internal' | 'buyer_public'
export function audienceName(value: Audience) { return value === 'buyer_public' ? '买家公开' : '客服内部' }
export interface KnowledgeDoc { id: number; title: string; audience: Audience; active_version: number | null; archived_at: string | null }
export interface DocVersion { version: number; filename: string; chunk_count: number; created_at: string; published_at: string | null }
export interface ImportResult { document: KnowledgeDoc; version: DocVersion; reused: boolean }
export interface Chunk { id: number; position: number; section_path: string[]; text: string }
export interface Source { title: string; audience: Audience; document_id: number; version: number; chunk_id: number; position: number; section_path: string[] }
export interface Template { key: string; label: string; active_version: number; activated_at: string }
export interface PromptVersion { version: number; content: string; published_at: string | null; created_at: string }
export const pageSize = 12
export function chunkLink(source: Source) {
  const page = Math.floor((source.position - 1) / pageSize) + 1
  return { path: library + '/' + source.document_id + '/versions/' + source.version, query: { page: String(page) }, hash: '#chunk-' + source.chunk_id }
}
export function useRequest() {
  const busy = ref(false)
  const error = ref('')
  async function run(action: () => Promise<void>) {
    if (busy.value) return
    busy.value = true
    error.value = ''
    try { await action() }
    catch (cause) { error.value = cause instanceof Error ? cause.message : '请求失败，请重试' }
    finally { busy.value = false }
  }
  return { busy, error, run }
}
