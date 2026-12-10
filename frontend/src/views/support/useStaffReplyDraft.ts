import { computed, onMounted, onScopeDispose, ref, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { account, api, ApiError, type StaffReplyDraft, type StaffReplyDraftContent } from '../../api/client'

export function useStaffReplyDraft(
  endpoint: string,
  allowed: () => boolean,
  snapshot: () => StaffReplyDraftContent | undefined,
  hydrate: (draft: StaffReplyDraft | null) => void,
) {
  const ready = ref(false)
  const saving = ref(false)
  const loadError = ref('')
  const saveError = ref('')
  const conflict = ref(false)
  const saved = ref<StaffReplyDraft | null>(null)
  const restored = ref(false)
  const username = account.value?.username
  const editor = [...crypto.getRandomValues(new Uint8Array(16))]
    .map(value => value.toString(16).padStart(2, '0')).join('')
  let sequence = 0
  let generation = 0
  let timer: ReturnType<typeof setTimeout> | undefined
  let operation: Promise<boolean> | undefined
  let sent: string | undefined

  function needsSave(content = snapshot()) {
    if (!ready.value || !allowed() || !content || (!saved.value?.text && !content.text)) return false
    const previous = saved.value
    return !previous || content.text !== previous.text || content.report_id !== previous.report_id
      || content.reply_action !== previous.reply_action || content.evidence_version !== previous.evidence_version
  }

  const dirty = computed(() => needsSave())
  const revision = computed(() => saved.value?.revision)
  const status = computed(() => {
    if (!ready.value && !loadError.value) return '正在读取草稿…'
    if (saving.value) return '正在保存草稿…'
    if (dirty.value && !saveError.value) return '草稿待保存'
    if (!saved.value?.text || saveError.value) return ''
    return restored.value ? '已恢复上次保存的草稿' : '草稿已保存'
  })

  async function restore() {
    const current = ++generation
    ready.value = false
    loadError.value = ''
    try {
      const value = await api<StaffReplyDraft | null>(endpoint)
      if (current !== generation || !allowed()) return
      saved.value = value
      restored.value = Boolean(value?.text)
      if (value?.text) hydrate(value)
      ready.value = true
    } catch (cause) {
      if (current === generation) loadError.value = cause instanceof Error ? cause.message : '无法读取已保存的草稿。'
    }
  }

  function payload(content: StaffReplyDraftContent) {
    return {
      ...content, editor_id: editor, edit_sequence: ++sequence, expected_revision: saved.value?.revision ?? null,
      expected_username: username,
    }
  }

  async function save(content: StaffReplyDraftContent) {
    const current = generation
    saving.value = true
    saveError.value = ''
    sent = JSON.stringify(content)
    try {
      const response = await api<StaffReplyDraft>(endpoint, payload(content), 'PUT', { keepalive: true })
      if (current !== generation) return false
      saved.value = response
      restored.value = false
      return true
    } catch (cause) {
      if (current === generation) {
        conflict.value = cause instanceof ApiError && cause.code === 'reply_draft_conflict'
        saveError.value = cause instanceof Error ? cause.message : '草稿保存失败，请重试。'
      }
      return false
    } finally {
      saving.value = false
      sent = undefined
    }
  }

  async function drain() {
    let content = snapshot()
    while (content && needsSave(content) && !conflict.value) {
      if (!await save(content)) return false
      content = snapshot()
    }
    return !dirty.value
  }

  function flush() {
    clearTimeout(timer)
    operation ??= drain().finally(() => { operation = undefined })
    return operation
  }

  async function resolveConflict() {
    const current = generation
    try {
      const remote = await api<StaffReplyDraft | null>(endpoint)
      if (current !== generation || !allowed()) return
      saved.value = remote
      conflict.value = false
      saveError.value = ''
      await flush()
    } catch (cause) {
      saveError.value = cause instanceof Error ? cause.message : '无法重新读取草稿版本。'
    }
  }

  function showConflict(message: string) {
    conflict.value = true
    saveError.value = message
  }

  function discardUnsaved() {
    hydrate(saved.value?.text ? saved.value : null)
    saveError.value = ''
    conflict.value = false
  }

  async function clearPublished() {
    clearTimeout(timer)
    saved.value = null
    restored.value = false
    hydrate(null)
    saveError.value = ''
    conflict.value = false
    if (allowed()) await restore()
  }

  function saveOnPageHide() {
    const content = snapshot()
    if (!username || !content || !needsSave(content) || conflict.value || sent === JSON.stringify(content)) return
    // keepalive 让刷新时已发出的草稿请求继续完成，不把正文写进浏览器存储。
    void fetch('/api' + endpoint, {
      method: 'PUT', keepalive: true, headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload(content)),
    }).catch(() => {})
  }

  watch(allowed, active => {
    if (active) void restore()
    else {
      generation++
      clearTimeout(timer)
      ready.value = false
      saved.value = null
      hydrate(null)
      conflict.value = false
      loadError.value = saveError.value = ''
    }
  }, { immediate: true })
  watch(snapshot, () => {
    clearTimeout(timer)
    if (dirty.value && !conflict.value) timer = setTimeout(() => void flush(), 300)
  })
  onBeforeRouteLeave(async () => allowed() ? await flush() : true)
  onMounted(() => window.addEventListener('pagehide', saveOnPageHide))
  onScopeDispose(() => {
    generation++
    clearTimeout(timer)
    window.removeEventListener('pagehide', saveOnPageHide)
  })

  return { ready, saving, loadError, saveError, conflict, dirty, revision, status, restore, flush,
    resolveConflict, showConflict, discardUnsaved, clearPublished }
}
