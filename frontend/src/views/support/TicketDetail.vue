<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { DialogContent, DialogPortal, DialogRoot, DialogTitle } from 'reka-ui'
import { account, api, ApiError, ticketTime, type ReplyPublication, type SupportTicket, type TicketEvent,
  type TicketPriority, type TicketStaff, type SupportReplyAction, type TrackingEvent } from '../../api/client'
import { isPublicTicketEvent, ticketTone, updatedTicket } from './ticketQueue'
import InvestigationDialog from './InvestigationDialog.vue'
import SignatureInvestigationPanel from './SignatureInvestigationPanel.vue'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import DialogOverlay from '../../components/tailadmin/ui/dialog/DialogOverlay.vue'
import DeskIcon from './DeskIcon.vue'
import DeskSpinner from './DeskSpinner.vue'
import { useDeskRefresh } from './useDeskRefresh'
import './case.css'
import StaffSelect from './StaffSelect.vue'
import SupportDialog from './SupportDialog.vue'
import TicketProgress from './TicketProgress.vue'
import { useRequest, type Source } from './knowledge'
import { useStaffReplyDraft } from './useStaffReplyDraft'

const props = defineProps<{ id: string }>()
const route = useRoute()
const sections = [
  { id: 'progress', label: '问题与进展' },
  { id: 'evidence', label: '订单与物流证据' },
  { id: 'verification', label: '内部核实与跟进' },
] as const
const activeSection = ref<(typeof sections)[number]['id']>('progress')
const ticket = ref<SupportTicket>()
const assignmentOpen = ref(false)
const assignmentCandidates = ref<TicketStaff[]>([])
const assignmentTarget = ref('')
const assignmentPrevious = ref<number | null>(null)
const assignmentReason = ref('')
const priorityChoice = ref<TicketPriority>('普通')
const priorityOptions = (['高', '普通', '低'] as const).map(value => ({ value, label: value }))
const assignmentOptions = computed(() => assignmentCandidates.value.map(staff => ({
  value: String(staff.id), label: staff.display_name + ' · #' + staff.id,
})))
const showPriority = computed(() => ticket.value?.can_process && (ticket.value.reopen_pending
  || !['已解决', '已关闭'].includes(ticket.value.status)))
const draft = ref('')
const reopenText = ref('')
const showVerification = ref(false)
const verificationSources = [
  { value: '驿站', label: '驿站' },
  { value: '快递公司／承运方', label: '快递公司／承运方' },
  { value: '商家／仓库', label: '商家／仓库' },
  { value: 'other', label: '其他' },
]
function emptyVerification() {
  return { source: '', otherSource: '', findings: '', verifiedAt: '', reference: '',
    tasks: [] as { key: number; text: string; dueAt: string }[] }
}
const verification = ref(emptyVerification())
let nextTaskKey = 0
let verificationRequest: { payload: string; id: string } | undefined
const followUpEditor = ref<{ noteId: number; taskId?: number; subject?: string; text: string }>()
const followUpFilter = ref('all')
const followUpFilters = [
  { value: 'all', label: '全部记录' },
  { value: 'pending', label: '未完成跟进' },
  { value: 'due', label: '已到期跟进' },
]
function isDue(value: string | null) {
  return value != null && Date.parse(value) <= Date.now()
}

function toTimestamp(value: string) {
  return value ? new Date(value).toISOString() : null
}
const verificationSource = computed(() => verification.value.source === 'other'
  ? verification.value.otherSource.trim()
  : verification.value.source)
const draftEvidenceVersion = ref<string>()
const reviewedDraftVersion = ref<string>()
const evidenceConflict = ref(false)
const selected = ref<number>()
const replyAction = ref<SupportReplyAction>('reply')
const reopenDecision = ref<'approve' | 'reject'>('approve')
const pending = ref(false)
const error = ref('')
const notice = ref('')
const assistantOpen = ref(false)
const assistantMedia = window.matchMedia('(max-width: 1080px)')
const assistantNarrow = ref(assistantMedia.matches)
const assistantDrawerOpen = computed(() => assistantNarrow.value && assistantOpen.value)
const assistantDrawerHost = ref<HTMLElement>()
const investigationOpen = ref(false)
const assistantMode = ref<'investigate' | 'draft'>('draft')
const assistantWidth = ref(360)
const assistantToggle = ref<InstanceType<typeof Button>>()
const replyInput = ref<HTMLTextAreaElement>()
const evidenceHeading = ref<HTMLHeadingElement>()
const draftRecheckButton = ref<InstanceType<typeof Button>>()
const replyActions = {
  reply: '回复并请买家补充', progress: '同步进展，继续核实',
  complete: '提供处理结果，等待买家确认', close: '说明原因并关闭工单',
}
const replyActionOptions = (Object.keys(replyActions) as (keyof typeof replyActions)[])
  .map(value => ({ value, label: replyActions[value] }))
const replyTargetStatus = {
  reply: '待买家补充', progress: '核实中', complete: '待买家确认', close: '已关闭',
} as const satisfies Record<SupportReplyAction, string>
const followUpResolutionOptions = [
  { value: 'cancel', label: '取消剩余待办' },
  { value: 'explain', label: '说明剩余待办的处理去向' },
]
const publishPreview = ref<{
  text: string; action: SupportReplyAction; reportId?: number; evidenceVersion: string; currentStatus: string
  followUps: { key: string; text: string }[]
}>()
const followUpResolution = ref<'cancel' | 'explain' | ''>('')
const followUpReason = ref('')
const publishError = ref('')
const publishAttempt = ref<{ id: string; endpoint: string; body: Record<string, unknown> }>()
const publicationReceipt = ref<ReplyPublication>()
const pendingPublicationId = ref<string>()
const publicationLookupError = ref('')
const publicationStorageKey = `parcel-echo:publication:${account.value?.username}:${props.id}`
try {
  const savedId = sessionStorage.getItem(publicationStorageKey)
  if (savedId && /^[0-9a-f]{32}$/.test(savedId)) pendingPublicationId.value = savedId
} catch { /* 仍可在当前页面重试。 */ }
const canConfirmPublish = computed(() => publishPreview.value && !pending.value
  && (!publishPreview.value.followUps.length || Boolean(followUpResolution.value && followUpReason.value.trim())))
const reopenOptions = [
  { value: 'approve', label: '批准重新开启' },
  { value: 'reject', label: '拒绝申请' },
] as const
const instruction = ref('')
interface DraftReply {
  draft: string; review: string | null; report_id: number | null; latest_event_id: number | null
  evidence_version: string
  source_investigation_id: string | null
  reply_action: typeof replyAction.value | null
  prompt_version: number; sources: Source[]
}
interface EvidenceReview {
  tracking_number: string
  latest_scan: TrackingEvent | null
  previous_scan: TrackingEvent | null
  scan_gap_hours: number | null
  signature: TrackingEvent | null
  evidence: NonNullable<NonNullable<SupportTicket['evidence']>['凭证']>
  station_report: TicketEvent | null
  buyer_statements: TicketEvent[]
  pending: string
  recommendation: string
  next_step: typeof replyAction.value | null
  latest_event_id: number | null
  evidence_version: string
}
const generated = ref<{ reply: DraftReply; action: typeof replyAction.value }>()
const { busy: generating, error: generationError, run: askAssistant } = useRequest()
const draftInvestigation = ref<{ id: string; evidenceVersion: string }>()
const investigationConflict = ref(false)
const evidenceReview = ref<EvidenceReview>()
const { busy: checking, error: evidenceError, run: reviewEvidence } = useRequest()
const path = '/support/tickets/' + encodeURIComponent(props.id)
const replyText = computed({
  get: () => draft.value,
  set: value => {
    if (!value.trim()) draftEvidenceVersion.value = undefined
    else if (!draft.value.trim()) draftEvidenceVersion.value = ticket.value?.evidence_version
    draft.value = value
  },
})
const replyStore = useStaffReplyDraft(path + '/reply-draft', () => Boolean(ticket.value?.can_process), () => {
  const version = draftEvidenceVersion.value ?? ticket.value?.evidence_version
  if (version) return {
    text: draft.value, reply_action: replyAction.value, report_id: selected.value ?? null, evidence_version: version,
  }
}, saved => {
  draft.value = saved?.text ?? ''
  draftEvidenceVersion.value = saved?.evidence_version
  replyAction.value = saved?.reply_action ?? 'reply'
  selected.value = saved?.report_id ?? undefined
  reviewedDraftVersion.value = undefined
  evidenceConflict.value = false
})
const { ready: draftReady, saving: draftSaving, loadError: draftLoadError, saveError: draftSaveError,
  conflict: draftSaveConflict, status: draftStatus } = replyStore
const currentEvidence = computed(() => {
  const snapshot = evidenceReview.value
  if (snapshot && snapshot.evidence_version === ticket.value?.evidence_version) return snapshot
})
const staleDraftInvestigation = computed(() => Boolean(draftInvestigation.value
  && (investigationConflict.value || draftInvestigation.value.evidenceVersion !== ticket.value?.evidence_version)))
const needsDraftReview = computed(() => Boolean(draft.value.trim() && draftEvidenceVersion.value
  && (evidenceConflict.value || draftEvidenceVersion.value !== ticket.value?.evidence_version)))
const canConfirmDraft = computed(() => Boolean(reviewedDraftVersion.value && reviewedDraftVersion.value === ticket.value?.evidence_version))
const isTrackingReview = computed(() => ticket.value?.issue_type === '物流异常')
const isDamageReview = computed(() => ticket.value?.issue_type === '包裹破损')
const usesScanReview = computed(() => isTrackingReview.value || isDamageReview.value)
const supportsEvidenceReview = computed(() => usesScanReview.value || ticket.value?.issue_type === '签收核实')
const evidenceTitle = computed(() => isDamageReview.value ? '破损材料' : '物流证据')
const signature = computed(() => currentEvidence.value ? currentEvidence.value.signature : ticket.value?.evidence?.签收)
const reports = computed(() => ticket.value?.events.filter(e => e.kind === 'station_report') ?? [])
const readyReports = computed(() => reports.value.filter(report =>
  !ticket.value?.events.some(e => e.source_report_id === report.id),
))
const unavailableDraftReport = computed(() => Boolean(draft.value.trim() && selected.value
  && !readyReports.value.some(report => report.id === selected.value)))
const reportOptions = computed(() => [
  { value: 0, label: '直接回复' },
  ...readyReports.value.map(report => ({ value: report.id, label: report.text })),
])
const reportChoice = computed({
  get: () => unavailableDraftReport.value ? 0 : selected.value ?? 0,
  set: (value: number) => { selected.value = value || undefined },
})
const published = computed(() => ticket.value?.events.filter(isPublicTicketEvent) ?? [])
const verificationNotes = computed(() => {
  const events = ticket.value?.events ?? []
  const records = new Map(ticket.value?.verification_records.map(record => [record.note_id, record]))
  const results = new Map<number, TicketEvent>()
  for (const event of events) {
    if (['verification_follow_up_result', 'verification_follow_up_disposition'].includes(event.kind)
      && event.source_report_id != null) {
      results.set(event.source_report_id, event)
    }
  }
  return events.filter(event => event.kind === 'verification_note').map(note => {
    const record = records.get(note.id)
    const tasks = (record?.tasks ?? []).filter(task => followUpFilter.value === 'all'
      || (!task.completed_at && !task.disposition && (followUpFilter.value === 'pending' || isDue(task.due_at))))
    const legacyPending = ticket.value?.pending_follow_up_ids.includes(note.id)
    return { note, record, result: results.get(note.id), tasks,
      visible: followUpFilter.value === 'all' || tasks.length > 0
        || (followUpFilter.value === 'pending' && legacyPending) }
  }).filter(entry => entry.visible)
})
const canCompleteFollowUp = computed(() => ticket.value?.can_process
  && !['已解决', '已关闭'].includes(ticket.value.status))
const pendingFollowUpCount = computed(() => canCompleteFollowUp.value && ticket.value
  ? ticket.value.pending_follow_up_ids.length + ticket.value.verification_records.reduce(
    (count, record) => count + record.tasks.filter(task => !task.completed_at && !task.disposition).length, 0)
  : 0)
const latestBuyerUpdate = computed(() => {
  const messages = published.value.filter(event => event.kind === 'buyer_message' || event.kind === 'reopen_requested')
  const latest = messages.at(-1)
  if (latest?.kind === 'buyer_message' && messages.length === 1 && latest.text === ticket.value?.question) return
  return latest
})
const effectiveReplyAction = computed(() => {
  const report = readyReports.value.find(item => item.id === selected.value)
  return report ? (report.outcome === 'found' ? 'complete' : 'reply') : replyAction.value
})
const replyMode = computed(() => replyActions[effectiveReplyAction.value])
const canPreviewPublish = computed(() => Boolean(ticket.value?.can_process && ticket.value.status === '核实中'
  && !pending.value && draftReady.value && !draftSaveConflict.value && !needsDraftReview.value
  && !unavailableDraftReport.value && draft.value.trim()))
const suggestedReply = computed(() => {
  const report = readyReports.value.find(item => item.id === selected.value)
  if (!report || ticket.value?.status !== '核实中') return ''
  return ('您好，关于您反馈的包裹问题，驿站核实结果如下：' + report.text.replace(/^模拟驿站反馈：/, '')).slice(0, 1500)
})

async function closeAssistant() {
  assistantOpen.value = false
  await nextTick()
  const button = assistantToggle.value?.$el as HTMLElement | undefined
  button?.focus()
}

function resizeAssistant(event: MediaQueryListEvent) {
  assistantNarrow.value = event.matches
}

async function focusReplyEditor() {
  if (assistantNarrow.value) assistantOpen.value = false
  activeSection.value = 'progress'
  await nextTick()
  replyInput.value?.focus()
}

async function moveTab(event: KeyboardEvent, index: number) {
  const destinations: Record<string, number> = { ArrowLeft: index - 1, ArrowRight: index + 1, Home: 0, End: sections.length - 1 }
  const offset = destinations[event.key]
  if (offset === undefined) return
  event.preventDefault()
  const section = sections[(offset + sections.length) % sections.length]!
  activeSection.value = section.id
  await nextTick()
  document.getElementById('ticket-tab-' + section.id)?.focus()
}

async function useSuggestedReply() {
  if (!draftReady.value || draft.value.trim() || !suggestedReply.value) return
  replyText.value = suggestedReply.value
  await focusReplyEditor()
}
function generate() {
  if (staleDraftInvestigation.value) return
  const reportId = selected.value
  const action = replyAction.value
  const source = draftInvestigation.value
  const evidence = currentEvidence.value
  return askAssistant(async () => {
    generated.value = undefined
    try {
      const reply = await api<DraftReply>(path + '/assistant', {
        message: instruction.value.trim() || '请根据当前核实情况给出处理建议，并起草面向买家的回复。',
        ...(reportId ? { report_id: reportId } : { reply_action: action }),
        ...(source ? { source_investigation_id: source.id, evidence_version: source.evidenceVersion }
          : { use_current_evidence: Boolean(evidence), evidence_version: evidence?.evidence_version }),
      })
      if (source && reply.source_investigation_id !== source.id) {
        throw new Error('草稿未能引用本次签收调查，请重试。')
      }
      generated.value = { reply, action: reply.reply_action ?? action }
    } catch (cause) {
      if (source && cause instanceof ApiError && cause.code === 'ticket_evidence_changed') {
        investigationConflict.value = true
        await request()
      }
      throw cause
    }
  })
}
function draftFromInvestigation(id: string, evidenceVersion: string) {
  if (!draftReady.value || pending.value || generating.value || ticket.value?.status !== '核实中' || draft.value.trim()) return
  if (evidenceVersion !== ticket.value.evidence_version) return
  draftInvestigation.value = { id, evidenceVersion }
  investigationConflict.value = false
  assistantMode.value = 'draft'
  return generate()
}
function clearDraftInvestigation() {
  draftInvestigation.value = undefined
  investigationConflict.value = false
  generated.value = undefined
  generationError.value = ''
}
function checkEvidence() {
  return reviewEvidence(async () => {
    const refreshed = await request()
    if (!refreshed) return
    const result = await api<EvidenceReview>(path + '/evidence')
    if (result.evidence_version !== refreshed.evidence_version) throw new Error('核对期间证据有更新，请重新核对。')
    evidenceReview.value = result
    if (needsDraftReview.value) reviewedDraftVersion.value = result.evidence_version
    generated.value = undefined
  })
}
async function recheckDraft() {
  if (supportsEvidenceReview.value) {
    await checkEvidence()
    activeSection.value = 'evidence'
    await nextTick()
    if (canConfirmDraft.value) evidenceHeading.value?.focus()
    return
  }
  const refreshed = await request()
  if (refreshed) reviewedDraftVersion.value = refreshed.evidence_version
}
async function keepReviewedDraft() {
  if (!canConfirmDraft.value) return
  draftEvidenceVersion.value = reviewedDraftVersion.value
  reviewedDraftVersion.value = undefined
  evidenceConflict.value = false
  void replyStore.flush()
  activeSection.value = 'progress'
  await nextTick()
  replyInput.value?.focus()
}
function draftFromEvidence() {
  const review = currentEvidence.value
  if (!draftReady.value || !review?.next_step || ticket.value?.status !== '核实中' || draft.value.trim()) return
  clearDraftInvestigation()
  const report = readyReports.value.find(item => item.id === review.station_report?.id)
  selected.value = report?.id
  replyAction.value = review.next_step
  assistantOpen.value = true
  assistantMode.value = 'draft'
  return generate()
}
const insertionHint = computed(() => {
  const result = generated.value
  if (!result) return ''
  if (!draftReady.value) return '请先完成已保存草稿的读取。'
  if (ticket.value?.status !== '核实中') return '工单进入核实中后可以填入回复。'
  if (result.reply.evidence_version !== ticket.value.evidence_version
    || result.reply.latest_event_id !== (ticket.value.events.at(-1)?.id ?? null)
    || result.reply.report_id !== (selected.value ?? null)
    || (!selected.value && result.action !== replyAction.value)) return '工单进展或回复方式已变化，请重新生成。'
  return draft.value.trim() ? '回复框已有内容，可在回复框继续编辑。' : ''
})
async function insertGenerated() {
  if (generated.value && !insertionHint.value) {
    draft.value = generated.value.reply.draft
    draftEvidenceVersion.value = generated.value.reply.evidence_version
    reviewedDraftVersion.value = undefined
    evidenceConflict.value = false
    await focusReplyEditor()
  }
}
async function openAssignment() {
  const current = ticket.value
  if (!current?.can_assign || pending.value) return
  if (assignmentOpen.value) {
    assignmentOpen.value = false
    return
  }
  pending.value = true
  error.value = ''
  try {
    assignmentCandidates.value = await api<TicketStaff[]>('/support/ticket-assignees')
    assignmentPrevious.value = current.assignee?.id ?? null
    assignmentTarget.value = ''
    assignmentReason.value = ''
    assignmentOpen.value = true
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '无法读取可分派客服。'
  } finally {
    pending.value = false
  }
}

async function saveOwnership(action: 'claim' | 'assignment' | 'priority') {
  if (pending.value) return
  pending.value = true
  error.value = ''
  notice.value = ''
  try {
    const body = action === 'assignment'
      ? { assignee_id: Number(assignmentTarget.value), previous_assignee_id: assignmentPrevious.value, reason: assignmentReason.value }
      : action === 'priority' ? { priority: priorityChoice.value } : {}
    ticket.value = await api<SupportTicket>(path + '/' + action, body)
    updatedTicket.value = ticket.value
    assignmentOpen.value = false
    notice.value = { claim: '已领取工单。', assignment: '已更新工单负责人。', priority: '已保存优先级。' }[action]
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '操作失败，请重试。'
    if (cause instanceof ApiError && cause.code === 'ticket_assignment_changed') {
      try {
        ticket.value = await api<SupportTicket>(path)
        updatedTicket.value = ticket.value
        assignmentPrevious.value = ticket.value.assignee?.id ?? null
      } catch { /* 保留原有冲突提示。 */ }
    }
  } finally {
    pending.value = false
  }
}

function openPublishPreview() {
  const current = ticket.value
  if (!canPreviewPublish.value || !current) return
  const action = effectiveReplyAction.value
  const followUps = action === 'close' ? [
    ...current.events.filter(event => current.pending_follow_up_ids.includes(event.id)).map(event => ({
      key: 'note-' + event.id, text: event.text.split('\n待跟进 · ').at(-1) ?? event.text,
    })),
    ...current.verification_records.flatMap(record => record.tasks
      .filter(task => !task.completed_at && !task.disposition)
      .map(task => ({ key: 'task-' + task.id, text: task.text }))),
  ] : []
  publishPreview.value = { text: draft.value.trim(), action, reportId: selected.value,
    evidenceVersion: draftEvidenceVersion.value ?? current.evidence_version,
    currentStatus: current.status, followUps }
  followUpResolution.value = ''
  followUpReason.value = ''
  publishError.value = ''
}

function rememberPublication(id?: string) {
  pendingPublicationId.value = id
  try {
    // 只保存用于查询的标识，回复正文和内部说明由服务端保管。
    if (id) sessionStorage.setItem(publicationStorageKey, id)
    else sessionStorage.removeItem(publicationStorageKey)
  } catch { /* 存储不可用时保留页面内的发布状态。 */ }
}

function showPublicationReceipt(result: SupportTicket) {
  ticket.value = result
  updatedTicket.value = result
  if (result.publication_receipt) publicationReceipt.value = result.publication_receipt
  rememberPublication()
  publicationLookupError.value = ''
}

async function checkPublicationReceipt() {
  const id = pendingPublicationId.value
  if (!id || pending.value || !ticket.value?.can_process) return
  pending.value = true
  publicationLookupError.value = ''
  try {
    const result = await api<SupportTicket>(path + '/publication-receipts/' + id)
    const sameDraft = replyStore.revision.value === id && !replyStore.dirty.value
    showPublicationReceipt(result)
    if (sameDraft) await replyStore.clearPublished()
    notice.value = '已找回本次发布回执。'
  } catch (cause) {
    publicationLookupError.value = cause instanceof ApiError && cause.status === 404
      ? '暂未查到回执。可再次查询，或从回复编辑区重新确认发布。'
      : '暂时无法查询回执，请恢复连接后重试。'
  } finally {
    pending.value = false
  }
}

function closePublishPreview() {
  if (pending.value) return
  publishPreview.value = undefined
  publishAttempt.value = undefined
}

async function focusPublishedReply() {
  activeSection.value = 'progress'
  await nextTick()
  document.getElementById('ticket-event-' + publicationReceipt.value?.event_id)?.focus()
}

async function showPendingFollowUps() {
  publishPreview.value = undefined
  followUpFilter.value = 'pending'
  followUpEditor.value = undefined
  activeSection.value = 'verification'
  await nextTick()
  document.getElementById('ticket-panel-verification')?.focus()
}

async function request(action?: 'start' | 'feedback' | 'reopen' | 'verification' | 'complete-follow-up') {
  if (pending.value || (action === 'feedback' && (!canConfirmPublish.value || (!publishAttempt.value
    && (!draftReady.value || needsDraftReview.value || unavailableDraftReport.value || draftSaveConflict.value))))) return
  if (action === 'verification' && (!verificationSource.value || !verification.value.findings.trim())) return
  pending.value = true
  error.value = ''
  notice.value = ''
  const hadReadyReports = readyReports.value.length > 0
  try {
    if (action === 'feedback') {
      const preview = publishPreview.value
      if (!preview) return
      publishError.value = ''
      if (!publishAttempt.value) {
        if (!await replyStore.flush() || !replyStore.revision.value) {
          publishPreview.value = undefined
          return
        }
        const id = replyStore.revision.value
        const data = { text: preview.text, evidence_version: preview.evidenceVersion, request_id: id,
          draft_revision: id, expected_status: replyTargetStatus[preview.action] }
        publishAttempt.value = {
          id, endpoint: path + (preview.reportId ? '/feedback' : '/messages'),
          body: preview.reportId ? { ...data, report_id: preview.reportId } : { ...data, action: preview.action,
            follow_up_resolution: preview.followUps.length && followUpResolution.value
              ? { action: followUpResolution.value, reason: followUpReason.value.trim() } : undefined },
        }
        rememberPublication(id)
      }
      // 重试复用已确认的原请求，服务端可能已发布并清除了该版本的草稿。
      const result = await api<SupportTicket>(publishAttempt.value.endpoint, publishAttempt.value.body)
      if (!result.publication_receipt) throw new Error('发布回执未返回。')
      publishAttempt.value = undefined
      showPublicationReceipt(result)
      publishPreview.value = undefined
      await replyStore.clearPublished()
    } else if (action === 'reopen') {
      ticket.value = await api<SupportTicket>(path + '/reopen', { approve: reopenDecision.value === 'approve', text: reopenText.value.trim() })
      reopenText.value = ''
    } else if (action === 'verification') {
      const payload = {
        source: verificationSource.value,
        findings: verification.value.findings,
        verified_at: toTimestamp(verification.value.verifiedAt),
        reference: verification.value.reference,
        tasks: verification.value.tasks.map(task => ({ text: task.text, due_at: toTimestamp(task.dueAt) })),
      }
      const serialized = JSON.stringify(payload)
      if (verificationRequest?.payload !== serialized) {
        const bytes = crypto.getRandomValues(new Uint8Array(16))
        verificationRequest = { payload: serialized, id: Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('') }
      }
      ticket.value = await api<SupportTicket>(path + '/verification-notes', {
        ...payload, request_id: verificationRequest.id,
      })
      verification.value = emptyVerification()
      verificationRequest = undefined
      showVerification.value = false
    } else if (action === 'complete-follow-up') {
      const editor = followUpEditor.value
      if (!editor || !editor.text.trim() || !canCompleteFollowUp.value) return
      const followUpPath = editor.taskId ? '/verification-tasks/' + editor.taskId : '/verification-notes/' + editor.noteId
      ticket.value = await api<SupportTicket>(path + followUpPath + '/complete', {
        text: editor.text.trim(),
      })
      followUpEditor.value = undefined
    } else {
      ticket.value = await api<SupportTicket>(path + (action ? '/start' : ''), action ? {} : undefined)
    }
    updatedTicket.value = ticket.value
    if (action) notice.value = {
      start: '已开始核实。',
      feedback: '回复已发布。',
      reopen: '重开申请审核已保存。',
      verification: '内部核实记录已保存。',
      'complete-follow-up': '跟进结果已保存。',
    }[action]
    if (!draft.value.trim()) {
      if (!hadReadyReports) selected.value = readyReports.value.at(-1)?.id
      else if (selected.value && !readyReports.value.some(e => e.id === selected.value)) selected.value = undefined
    }
    return ticket.value
  } catch (cause) {
    if (action === 'feedback' && publishAttempt.value) {
      if (!(cause instanceof ApiError) || cause.status >= 500 || cause.status === 408 || cause.status === 401) {
        publishError.value = '未收到发布回执。连接恢复后，可重试同一次发布。'
        return
      }
      publishAttempt.value = undefined
      if (cause.code !== 'publication_request_conflict') rememberPublication()
    }
    if (action === 'feedback' && cause instanceof ApiError && cause.code === 'ticket_evidence_changed') {
      publishPreview.value = undefined
      evidenceConflict.value = true
      reviewedDraftVersion.value = undefined
      evidenceReview.value = undefined
      pending.value = false
      await nextTick()
      const button = draftRecheckButton.value?.$el as HTMLElement | undefined
      button?.focus()
    } else if (action === 'feedback' && cause instanceof ApiError && cause.code === 'reply_draft_conflict') {
      publishPreview.value = undefined
      replyStore.showConflict(cause.message)
    } else if (action === 'feedback' && publishPreview.value) {
      publishError.value = cause instanceof Error ? cause.message : '发布失败，请重试。'
      if (cause instanceof ApiError && ['close_follow_ups_pending', 'reply_target_changed',
        'ticket_assigned_elsewhere', 'ticket_unassigned', 'publication_request_conflict'].includes(cause.code ?? '')) {
        error.value = publishError.value
        publishPreview.value = undefined
        try {
          ticket.value = await api<SupportTicket>(path)
          updatedTicket.value = ticket.value
        } catch { /* 保留原有发布提示。 */ }
      }
    } else {
      error.value = cause instanceof Error ? cause.message : '工单操作失败'
      if (cause instanceof ApiError && ['ticket_assigned_elsewhere', 'ticket_unassigned'].includes(cause.code ?? '')) {
        try {
          ticket.value = await api<SupportTicket>(path)
          updatedTicket.value = ticket.value
        } catch { /* 保留原有权限提示。 */ }
      }
    }
  }
  finally { pending.value = false }
}
watch(() => ticket.value?.priority, value => { if (value) priorityChoice.value = value })
watch(() => ticket.value?.can_process, allowed => {
  if (allowed) return
  assistantOpen.value = false
  publishPreview.value = undefined
  publishAttempt.value = undefined
  publicationReceipt.value = undefined
  investigationOpen.value = false
  evidenceReview.value = undefined
  generated.value = undefined
  showVerification.value = false
  verification.value = emptyVerification()
  verificationRequest = undefined
  followUpEditor.value = undefined
  reopenText.value = ''
})
onMounted(() => {
  assistantMedia.addEventListener('change', resizeAssistant)
  void request().then(() => checkPublicationReceipt())
})
onBeforeUnmount(() => assistantMedia.removeEventListener('change', resizeAssistant))
const { refreshing, refresh } = useDeskRefresh(() => request(), () => pending.value)
</script>

<template>
  <article class="support-page staff-ticket">
    <header class="staff-ticket-head">
      <div>
        <div class="case-path">
          <RouterLink :to="{ path: '/manage/tickets', query: route.query }">工单</RouterLink>
          <DeskIcon name="right" /> #{{ id }}
          <span v-if="ticket" :data-state="ticketTone(ticket.status)">{{ ticket.status }}</span>
        </div>
        <h1 v-if="ticket">{{ ticket.title }}</h1>
      </div>
      <div class="staff-ticket-actions">
        <button class="square" title="刷新工单" :disabled="pending || refreshing" @click="refresh"><DeskIcon name="refresh" /></button>
        <Button v-if="ticket?.can_assign" variant="outline" :disabled="pending" :aria-expanded="assignmentOpen"
          @click="openAssignment">{{ ticket.assignee ? '转派工单' : '分配工单' }}</Button>
        <Button v-if="ticket?.can_claim" :disabled="pending" @click="saveOwnership('claim')">领取工单</Button>
        <Button v-if="ticket?.can_process" ref="assistantToggle" variant="outline" class="staff-ai-button" :aria-expanded="assistantOpen"
          :aria-haspopup="assistantNarrow ? 'dialog' : undefined" aria-controls="ticket-assistant"
          @click="assistantOpen = !assistantOpen">{{ assistantOpen ? '收起 AI 助手' : '打开 AI 助手' }}</Button>
        <Button v-if="ticket?.can_process && ticket.status === '待核实'" :disabled="pending" @click="request('start')">开始核实</Button>
      </div>
    </header>
    <DeskSpinner v-if="refreshing || (pending && !ticket)" />
    <div v-show="!refreshing">
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <section v-if="ticket?.can_process && pendingPublicationId && !publishPreview" class="support-card support-detail-card"
      aria-label="待确认的发布">
      <p>{{ publicationLookupError || '这次发布尚未收到回执。' }}</p>
      <Button type="button" size="sm" variant="outline" :disabled="pending" @click="checkPublicationReceipt">查询发布回执</Button>
    </section>
    <section v-if="publicationReceipt" class="support-card support-detail-card" aria-labelledby="publication-receipt-title">
      <h2 id="publication-receipt-title">发布回执</h2>
      <p>发布人 {{ publicationReceipt.published_by.display_name }} · {{ ticketTime(publicationReceipt.published_at) }}
        · 发布后状态 {{ publicationReceipt.status_after }}</p>
      <Button type="button" variant="link" size="sm" @click="focusPublishedReply">查看这条回复</Button>
    </section>
    <Transition name="staff-tab">
      <p v-if="notice" class="staff-notice" role="status">{{ notice }}</p>
    </Transition>

    <section v-if="ticket?.can_assign && assignmentOpen" class="support-card support-detail-card" aria-label="分配工单">
      <form class="resource-fields" @submit.prevent="saveOwnership('assignment')">
        <StaffSelect v-model="assignmentTarget" label="接手客服" placeholder="请选择接手客服" :disabled="pending"
          :options="assignmentOptions.filter(option => option.value !== String(ticket?.assignee?.id))" required />
        <label>分派原因<textarea v-model="assignmentReason" rows="2" maxlength="500" required :disabled="pending" /></label>
        <Button type="submit" :disabled="pending || !assignmentTarget || Number(assignmentTarget) === ticket.assignee?.id || !assignmentReason.trim()">
          {{ ticket.assignee ? '确认转派' : '确认分配' }}
        </Button>
      </form>
    </section>

    <div v-if="ticket" class="support-detail staff-ticket-grid" :class="{ 'with-assistant': assistantOpen && !assistantNarrow }"
      :style="{ '--assistant-width': assistantWidth + 'px' }">
      <div class="support-detail-main">
      <div class="staff-ticket-tabs" role="tablist" aria-label="工单详情">
        <button v-for="(section, index) in sections" :id="'ticket-tab-' + section.id" :key="section.id" type="button"
          role="tab" :aria-selected="activeSection === section.id" :aria-controls="'ticket-panel-' + section.id"
          :tabindex="activeSection === section.id ? 0 : -1" @click="activeSection = section.id" @keydown="moveTab($event, index)">
          {{ section.label }}
          <span v-if="section.id === 'verification' && pendingFollowUpCount" class="staff-follow-up-count">
            {{ pendingFollowUpCount }} 项待跟进
          </span>
        </button>
      </div>
      <section v-show="activeSection === 'progress'" id="ticket-panel-progress" class="staff-ticket-panel"
        role="tabpanel" aria-labelledby="ticket-tab-progress" tabindex="0">
      <section class="support-card support-detail-card">
        <h2>买家反馈</h2>
        <p class="ticket-reply">{{ ticket.question || '暂无关联调查中的买家反馈。' }}</p>
        <template v-if="latestBuyerUpdate">
          <h3 class="buyer-update-title">{{ latestBuyerUpdate.kind === 'reopen_requested' ? '申请重新开启' : '买家最新补充' }}
            <small>{{ ticketTime(latestBuyerUpdate.occurred_at) }}</small>
          </h3>
          <p class="ticket-reply">{{ latestBuyerUpdate.text }}</p>
        </template>
      </section>
      <section class="support-card support-detail-card">
        <h2>公开进展</h2>
        <TicketProgress :events="published" :publications="ticket.reply_publications" />
        <form v-if="ticket.can_process && ticket.status === '核实中'" @submit.prevent="openPublishPreview">
          <StaffSelect v-if="readyReports.length" v-model="reportChoice" label="依据的反馈"
            :options="reportOptions" :disabled="pending || generating || !draftReady" />
          <StaffSelect v-if="!selected" v-model="replyAction" label="处理方式"
            :options="replyActionOptions" :disabled="pending || generating || !draftReady" />
          <p v-else-if="!unavailableDraftReport" class="muted">发布后将{{ replyMode }}。</p>
          <div v-if="unavailableDraftReport" class="draft-review">
            <p role="status">之前选用的驿站反馈已不可发布，请重新选择回复依据。</p>
            <Button type="button" variant="outline" size="sm" :disabled="pending" @click="selected = undefined">改为直接回复</Button>
          </div>
          <label for="support-reply">{{ effectiveReplyAction === 'close' ? '给买家的关闭理由' : '给买家的回复' }}
            <textarea id="support-reply" ref="replyInput" v-model="replyText" maxlength="1500" rows="4"
              :disabled="pending || !draftReady" @blur="replyStore.flush()"></textarea>
          </label>
          <small v-if="draftStatus" class="muted" role="status">{{ draftStatus }}</small>
          <div v-if="draftLoadError || draftSaveError" class="draft-review">
            <p role="alert">{{ draftLoadError || draftSaveError }}</p>
            <Button v-if="draftLoadError" type="button" variant="outline" size="sm" @click="replyStore.restore">重新读取草稿</Button>
            <template v-else>
              <Button v-if="draftSaveConflict" type="button" variant="outline" size="sm" :disabled="draftSaving"
                @click="replyStore.resolveConflict">用当前内容覆盖保存</Button>
              <Button v-else type="button" variant="outline" size="sm" :disabled="draftSaving"
                @click="replyStore.flush">重试保存</Button>
              <Button type="button" variant="outline" size="sm" :disabled="draftSaving"
                @click="replyStore.discardUnsaved">放弃本次未保存的修改</Button>
            </template>
          </div>
          <div v-if="needsDraftReview" class="draft-review">
            <p role="status">工单进展或物流证据已更新，已保留你编辑的回复。</p>
            <template v-if="canConfirmDraft">
              <p>请对照最新记录检查回复，确认后可继续发布。</p>
              <Button type="button" variant="outline" size="sm" :disabled="pending || checking"
                @click="keepReviewedDraft">已核对，保留此稿</Button>
            </template>
            <Button v-else ref="draftRecheckButton" type="button" variant="outline" size="sm" :disabled="pending || checking || generating"
              @click="recheckDraft">重新核对当前依据</Button>
          </div>
          <Button type="submit" :disabled="!canPreviewPublish">预览并确认{{ effectiveReplyAction === 'close' ? '关闭' : '发布' }}</Button>
        </form>
        <p v-else-if="ticket.status === '待买家补充'" class="muted">等待买家留言，收到补充后可以继续回复。</p>
        <form v-else-if="ticket.can_process && ticket.reopen_pending" @submit.prevent="request('reopen')">
          <StaffSelect v-model="reopenDecision" label="重新开启审核" :options="reopenOptions" :disabled="pending" />
          <label for="reopen-decision">审核说明
            <textarea id="reopen-decision" v-model="reopenText" maxlength="1500" rows="3" :disabled="pending"></textarea>
          </label>
          <Button type="submit" :disabled="pending || !reopenText.trim()">提交审核结果</Button>
        </form>
      </section>
      </section>
      <section v-show="activeSection === 'evidence'" id="ticket-panel-evidence" class="staff-ticket-panel"
        role="tabpanel" aria-labelledby="ticket-tab-evidence" tabindex="0">
      <section class="support-card support-detail-card">
        <div class="evidence-heading">
          <h2>订单与物流</h2>
          <Button v-if="ticket.can_process && supportsEvidenceReview" variant="outline" size="sm"
            :disabled="checking || pending || generating" @click="checkEvidence">
            {{ checking ? '正在核对…' : `${evidenceReview ? '重新核对' : '核对'}${evidenceTitle}` }}
          </Button>
        </div>
        <p v-if="evidenceError" class="error" role="alert">{{ evidenceError }}</p>
        <dl>
          <dt>订单号</dt><dd>{{ ticket.order_number }}</dd>
          <dt>运单号</dt><dd>{{ currentEvidence?.tracking_number || ticket.tracking_number || ticket.evidence?.运单号 || '暂无记录' }}</dd>
          <template v-if="!usesScanReview">
            <dt>签收记录</dt>
            <dd v-if="signature">
              {{ signature.status }} · {{ signature.location }} ·
              {{ ticketTime(signature.occurred_at) }} · 事件 #{{ signature.sequence }}
            </dd>
            <dd v-else>暂无签收记录</dd>
          </template>
        </dl>
        <section v-if="ticket.can_process && currentEvidence" class="evidence-review" aria-live="polite" aria-labelledby="evidence-review-title">
          <h3 id="evidence-review-title" ref="evidenceHeading" tabindex="-1">本次核对结果</h3>
          <dl>
            <dt>最新物流</dt>
            <dd v-if="currentEvidence.latest_scan">
              {{ currentEvidence.latest_scan.status }} · {{ currentEvidence.latest_scan.location }}<template v-if="usesScanReview">
                <br>{{ ticketTime(currentEvidence.latest_scan.occurred_at) }}</template>
            </dd>
            <dd v-else>暂无物流扫描记录</dd>
            <template v-if="isTrackingReview && currentEvidence.scan_gap_hours !== null">
              <dt>距最近扫描</dt>
              <dd>{{ currentEvidence.scan_gap_hours === 0 ? '不足 1 小时' : `${currentEvidence.scan_gap_hours} 小时` }}</dd>
            </template>
            <dt>待核实</dt><dd>{{ currentEvidence.pending }}</dd>
            <dt>建议下一步</dt><dd>{{ currentEvidence.recommendation }}</dd>
          </dl>
          <details v-if="!isTrackingReview || currentEvidence.latest_scan" class="ticket-evidence">
            <summary class="support-button small">查看原始记录</summary>
            <dl v-if="usesScanReview">
              <template v-if="isDamageReview">
                <dt>买家陈述</dt>
                <dd v-if="currentEvidence.buyer_statements.length">
                  <ul class="damage-statements">
                    <li v-for="(statement, index) in currentEvidence.buyer_statements" :key="statement.id">
                      <small>{{ statement.kind === 'reopen_requested' ? '重开说明' : index === 0 ? '初次描述' : '补充说明' }} · {{ ticketTime(statement.occurred_at) }}</small>
                      <p class="ticket-reply">{{ statement.text }}</p>
                    </li>
                  </ul>
                </dd>
                <dd v-else>暂无文字描述</dd>
              </template>
              <template v-if="currentEvidence.latest_scan">
                <dt>最近扫描</dt>
                <dd>{{ currentEvidence.latest_scan.source }} · 事件 #{{ currentEvidence.latest_scan.sequence }}<br>{{ currentEvidence.latest_scan.description }}</dd>
              </template>
              <template v-if="currentEvidence.previous_scan">
                <dt>上一条扫描</dt>
                <dd>{{ currentEvidence.previous_scan.status }} · {{ currentEvidence.previous_scan.location }}<br>
                  {{ ticketTime(currentEvidence.previous_scan.occurred_at) }} · {{ currentEvidence.previous_scan.source }} · 事件 #{{ currentEvidence.previous_scan.sequence }}<br>
                  {{ currentEvidence.previous_scan.description }}</dd>
              </template>
            </dl>
            <dl v-else>
              <dt>签收扫描</dt>
              <dd v-if="currentEvidence.signature">
                {{ ticketTime(currentEvidence.signature.occurred_at) }} · {{ currentEvidence.signature.location }} ·
                {{ currentEvidence.signature.source }} · 事件 #{{ currentEvidence.signature.sequence }}
              </dd>
              <dd v-else>暂无签收扫描</dd>
              <dt>签收凭证</dt>
              <dd v-if="currentEvidence.evidence.length">
                <ul><li v-for="record in currentEvidence.evidence" :key="record.材料编号">{{ record.材料编号 }} · {{ record.说明 }}</li></ul>
              </dd>
              <dd v-else>暂无对应凭证</dd>
              <dt>最近驿站反馈</dt>
              <dd v-if="currentEvidence.station_report">
                {{ ticketTime(currentEvidence.station_report.occurred_at) }} · {{ currentEvidence.station_report.text }}
              </dd>
              <dd v-else>暂无驿站反馈</dd>
            </dl>
          </details>
          <Button v-if="currentEvidence.next_step && ticket.status === '核实中'" size="sm" variant="outline"
            :disabled="!draftReady || checking || pending || generating || Boolean(draft.trim())" @click="draftFromEvidence">按建议生成草稿</Button>
        </section>
        <p v-else-if="evidenceReview" class="muted" role="status">工单进展已更新，请重新核对{{ evidenceTitle }}。</p>
        <template v-if="ticket.evidence">
          <details class="ticket-evidence">
            <summary class="support-button small">查看买家转接时的证据</summary>
            <ul v-if="ticket.evidence.凭证?.length">
              <li v-for="record in ticket.evidence.凭证" :key="record.材料编号">{{ record.材料编号 }} · {{ record.说明 }}</li>
            </ul>
            <p v-else>未查到对应的驿站核实凭证。</p>
            <p><b>待核实</b> · {{ ticket.evidence.待核实 }}</p>
          </details>
        </template>
        <Button v-if="ticket.can_process && ticket.investigation_id" variant="outline" size="sm" @click="investigationOpen = true">查看买家端 AI 调查记录</Button>
      </section>
      </section>
      <section v-show="activeSection === 'verification'" id="ticket-panel-verification" class="staff-ticket-panel"
        role="tabpanel" aria-labelledby="ticket-tab-verification" tabindex="0">
      <p v-if="!ticket.can_process && account?.role !== 'admin'" class="muted">
        {{ ticket.can_claim ? '领取工单后可查看内部核实记录与跟进事项。' : '当前账号无权查看此工单的内部记录。' }}
      </p>
      <template v-else>
      <section v-if="showPriority || ticket.assignments.length" class="support-card support-detail-card">
        <h2>工单归属与优先级</h2>
        <form v-if="showPriority" class="resource-fields" @submit.prevent="saveOwnership('priority')">
          <StaffSelect v-model="priorityChoice" label="优先级" :options="priorityOptions" :disabled="pending" />
          <Button type="submit" size="sm" :disabled="pending || priorityChoice === ticket.priority">保存优先级</Button>
        </form>
        <ol v-if="ticket.assignments.length" class="ticket-timeline">
          <li v-for="entry in ticket.assignments" :key="entry.id">
            <small>{{ ticketTime(entry.occurred_at) }} · {{ entry.actor.display_name }}</small>
            <p v-if="entry.action === 'claim'">领取工单 · {{ entry.assignee.display_name }}</p>
            <p v-else-if="entry.action === 'transfer'">转派 · {{ entry.previous_assignee?.display_name }} → {{ entry.assignee.display_name }}</p>
            <p v-else>分配 · {{ entry.assignee.display_name }}</p>
            <p v-if="entry.reason" class="ticket-reply">{{ entry.reason }}</p>
          </li>
        </ol>
      </section>
      <section v-if="!usesScanReview || reports.length" class="support-card support-detail-card">
        <h2>驿站反馈 <small>内部核实记录 · 模拟</small></h2>
        <p v-if="!reports.length" class="muted">暂无驿站反馈。</p>
        <ul v-else class="ticket-timeline">
          <li v-for="report in reports" :key="report.id">
            <small>{{ ticketTime(report.occurred_at) }}</small>
            <p>{{ report.text }}</p>
          </li>
        </ul>
      </section>
      <section class="support-card support-detail-card" aria-labelledby="verification-notes-title">
        <div class="evidence-heading">
          <h2 id="verification-notes-title">内部核实记录 <small>仅客服可见</small></h2>
          <Button v-if="ticket.can_process && ticket.status === '核实中'" type="button" variant="outline" size="sm" :disabled="pending"
            :aria-expanded="showVerification" aria-controls="verification-form" @click="showVerification = !showVerification">
            {{ showVerification ? '收起记录表单' : '添加核实记录' }}
          </Button>
        </div>
        <form v-if="ticket.can_process && showVerification && ticket.status === '核实中'" id="verification-form" class="resource-fields"
          @submit.prevent="request('verification')">
          <StaffSelect v-model="verification.source" label="核实对象" placeholder="请选择核实对象"
            :options="verificationSources" required :disabled="pending" />
          <label v-if="verification.source === 'other'">其他核实对象
            <input v-model.trim="verification.otherSource" maxlength="100" placeholder="例如，小区物业" required :disabled="pending">
          </label>
          <label>核实结果<textarea v-model="verification.findings" rows="3" maxlength="1000" required :disabled="pending" /></label>
          <label>核实时间（留空使用保存时间）
            <input v-model="verification.verifiedAt" type="datetime-local" :disabled="pending">
          </label>
          <label>材料来源（选填）
            <input v-model.trim="verification.reference" maxlength="300" placeholder="例如，驿站入库登记编号" :disabled="pending">
          </label>
          <fieldset v-for="(task, index) in verification.tasks" :key="task.key" class="resource-fields">
            <legend>跟进事项 {{ index + 1 }}</legend>
            <label>跟进内容<textarea v-model.trim="task.text" rows="2" maxlength="500" required :disabled="pending" /></label>
            <label>预计跟进时间（选填）<input v-model="task.dueAt" type="datetime-local" :disabled="pending"></label>
            <Button type="button" variant="outline" size="xs" :disabled="pending"
              @click="verification.tasks.splice(index, 1)">移除事项</Button>
          </fieldset>
          <Button type="button" variant="outline" size="sm" :disabled="pending || verification.tasks.length >= 10"
            @click="verification.tasks.push({ key: nextTaskKey++, text: '', dueAt: '' })">添加跟进事项</Button>
          <Button type="submit" size="sm" :disabled="pending || !verificationSource || !verification.findings.trim()
            || verification.tasks.some(task => !task.text)">
            {{ pending ? '正在保存…' : '保存内部记录' }}
          </Button>
        </form>
        <StaffSelect v-if="ticket.events.some(event => event.kind === 'verification_note')" v-model="followUpFilter"
          label="筛选内部记录" :options="followUpFilters" />
        <p v-if="!verificationNotes.length && !showVerification" class="muted">
          {{ followUpFilter === 'all' ? '暂无内部核实记录。' : '没有符合条件的跟进事项。' }}
        </p>
        <ul v-if="verificationNotes.length" class="ticket-timeline" aria-live="polite">
          <li v-for="{ note, record, result, tasks } in verificationNotes" :key="note.id">
            <small>
              <template v-if="record">核实时间 {{ ticketTime(record.verified_at) }} · 记录人 {{ record.recorded_by.display_name }}</template>
              <template v-else>保存时间 {{ ticketTime(note.occurred_at) }} · 历史记录未保存核实时间和记录人</template>
            </small>
            <p class="ticket-reply">{{ note.text }}</p>
            <p v-if="record?.reference" class="ticket-reply">材料来源 · {{ record.reference }}</p>
            <small v-if="note.outcome === 'follow_up_completed'">已跟进</small>
            <div v-if="result">
              <small>{{ result.kind === 'verification_follow_up_disposition'
                ? (result.outcome === 'cancel' ? '关闭时已取消' : '关闭时已说明处理去向') : '跟进结果' }}
                · {{ ticketTime(result.occurred_at) }}</small>
              <p class="ticket-reply">{{ result.text }}</p>
            </div>
            <Button v-if="!followUpEditor && canCompleteFollowUp && ticket.pending_follow_up_ids.includes(note.id)"
              type="button" variant="outline" size="xs" :disabled="pending"
              @click="followUpEditor = { noteId: note.id, text: '' }">标记已跟进</Button>
            <ul v-if="tasks.length" class="ticket-follow-up-list">
              <li v-for="task in tasks" :key="task.id">
                <p class="ticket-reply">{{ task.text }}</p>
                <small v-if="task.due_at">预计跟进 {{ ticketTime(task.due_at) }}<template v-if="!task.completed_at && !task.disposition && isDue(task.due_at)"> · 已到期</template></small>
                <template v-if="task.completed_at">
                  <small>已完成 · {{ ticketTime(task.completed_at) }}
                    <template v-if="task.completed_by"> · {{ task.completed_by.display_name }}</template>
                  </small>
                  <p class="ticket-reply">跟进结果 · {{ task.result }}</p>
                </template>
                <template v-else-if="task.disposition">
                  <small>{{ task.disposition.outcome === 'cancel' ? '关闭时已取消' : '关闭时已说明处理去向' }}
                    · {{ ticketTime(task.disposition.occurred_at) }}
                    <template v-if="task.disposition_by"> · {{ task.disposition_by.display_name }}</template>
                  </small>
                  <p class="ticket-reply">内部说明 · {{ task.disposition.text }}</p>
                </template>
                <template v-else>
                  <small>待跟进 · 负责人 {{ ticket.assignee?.display_name ?? '待分配' }}</small>
                  <Button v-if="!followUpEditor && canCompleteFollowUp" type="button" variant="outline" size="xs"
                    :disabled="pending" @click="followUpEditor = { noteId: note.id, taskId: task.id, subject: task.text, text: '' }">
                    标记已跟进
                  </Button>
                </template>
              </li>
            </ul>
            <form v-if="followUpEditor && followUpEditor.noteId === note.id && canCompleteFollowUp" class="resource-fields"
              @submit.prevent="request('complete-follow-up')">
              <p v-if="followUpEditor.subject" class="ticket-reply">{{ followUpEditor.subject }}</p>
              <label>跟进结果
                <textarea v-model="followUpEditor.text" rows="3" maxlength="1500" required :disabled="pending"
                  placeholder="例如，承运方查到交接记录，包裹已转到另一驿站。" />
              </label>
              <div class="evidence-heading">
                <Button type="submit" size="xs" :disabled="pending || !followUpEditor.text.trim()">保存结果并完成</Button>
                <Button type="button" variant="outline" size="xs" :disabled="pending"
                  @click="followUpEditor = undefined">取消</Button>
              </div>
            </form>
          </li>
        </ul>
      </section>
      </template>
      </section>
      </div>
      <aside v-if="!assistantOpen || assistantNarrow" class="case-info" aria-label="工单信息">
        <h2>工单信息</h2>
        <dl>
          <dt>问题类型</dt><dd>{{ ticket.issue_type }}</dd>
          <dt>负责人</dt><dd>{{ ticket.assignee?.display_name || '未分配' }}</dd>
          <dt>优先级</dt><dd>{{ ticket.priority }}</dd>
          <dt>订单</dt><dd><RouterLink :to="'/manage/orders/' + encodeURIComponent(ticket.order_number)"><DeskIcon name="orders" />{{ ticket.order_number }}</RouterLink></dd>
          <dt>运单</dt><dd>
            <RouterLink v-if="ticket.parcel_id" :to="'/manage/parcels/' + ticket.parcel_id"><DeskIcon name="parcels" />{{ ticket.tracking_number || '查看物流' }}</RouterLink>
            <template v-else>{{ ticket.tracking_number || '暂无记录' }}</template>
          </dd>
        </dl>
        <p v-if="!ticket.can_process" class="muted">{{ ticket.can_claim ? '领取后可核实并回复买家。' : '当前为只读预览。' }}</p>
      </aside>
      <DialogRoot v-if="ticket.can_process" :open="assistantDrawerOpen" :unmount-on-hide="false"
        @update:open="open => { if (!open) void closeAssistant() }">
      <Teleport :to="assistantDrawerHost ?? 'body'" :disabled="!assistantNarrow || !assistantDrawerHost">
      <Transition name="staff-assistant" :css="!assistantNarrow">
      <aside v-show="assistantOpen || (assistantNarrow && Boolean(assistantDrawerHost))"
        id="ticket-assistant" class="support-card support-assistant staff-assistant"
        :role="assistantNarrow ? 'presentation' : undefined" :aria-labelledby="assistantNarrow ? undefined : 'assistant-title'">
        <header class="support-card-head">
          <div>
            <DialogTitle v-if="assistantNarrow">工单 AI 助手</DialogTitle>
            <h2 v-else id="assistant-title">工单 AI 助手</h2>
            <p>工单 #{{ ticket.id }} · {{ ticket.order_number }}</p>
          </div>
          <Button variant="ghost" size="icon-sm" :aria-label="assistantNarrow ? '关闭 AI 助手' : '收起 AI 助手'"
            @click="closeAssistant">×</Button>
        </header>
        <div class="support-assistant-body">
          <label v-if="!assistantNarrow" class="staff-assistant-width">面板宽度
            <input v-model.number="assistantWidth" type="range" min="300" max="440" step="20">
          </label>
          <div class="support-filters" role="group" aria-label="助手操作">
            <Button v-if="ticket.issue_type === '签收核实'" :variant="assistantMode === 'investigate' ? 'default' : 'outline'" size="xs"
              :aria-pressed="assistantMode === 'investigate'" @click="assistantMode = 'investigate'">AI 签收调查</Button>
            <Button :variant="assistantMode === 'draft' ? 'default' : 'outline'" size="xs"
              :aria-pressed="assistantMode === 'draft'" @click="assistantMode = 'draft'">回复草稿</Button>
          </div>
          <SignatureInvestigationPanel v-if="ticket.issue_type === '签收核实'" v-show="assistantMode === 'investigate'"
            :ticket-id="ticket.id" :evidence-version="ticket.evidence_version" :active="assistantOpen && assistantMode === 'investigate'"
            :pending="pending || generating" :can-draft="draftReady && ticket.status === '核实中'" :draft-occupied="Boolean(draft.trim())"
            @draft="draftFromInvestigation" @refresh="request()" />
          <div v-if="ticket.investigation_id" class="staff-source-summary">
            <p v-if="ticket.evidence?.待核实"><strong>来源调查待核实</strong> · {{ ticket.evidence.待核实 }}</p>
            <Button variant="outline" size="xs" @click="investigationOpen = true">查看来源调查</Button>
          </div>
          <template v-if="assistantMode === 'draft'">
            <form v-if="ticket.status === '核实中'" class="resource-fields" @submit.prevent="generate">
              <p class="muted">当前回复方式 · {{ replyMode }}</p>
              <template v-if="draftInvestigation">
                <p v-if="staleDraftInvestigation" class="muted" role="status">该调查的证据已更新，请重新调查后再起草。</p>
                <p v-else class="muted">起草依据 · 本次签收调查</p>
                <Button v-if="staleDraftInvestigation" type="button" variant="outline" size="xs"
                  :disabled="pending" @click="assistantMode = 'investigate'">返回签收调查</Button>
                <Button v-else type="button" variant="ghost" size="xs" :disabled="generating"
                  @click="clearDraftInvestigation">改用常规起草</Button>
              </template>
              <label>起草要求（选填）<textarea v-model="instruction" rows="2" maxlength="1200" /></label>
              <Button type="submit" size="sm" :disabled="generating || pending || staleDraftInvestigation">
                {{ generating ? '正在整理工单…' : '生成处理建议与草稿' }}
              </Button>
            </form>
            <p v-else class="muted">工单进入核实中后可以生成回复草稿。</p>
            <p v-if="generationError" class="error" role="alert">{{ generationError }}</p>
            <section v-if="generated" aria-live="polite">
              <template v-if="generated.reply.review">
                <h3>处理建议 <small>仅客服可见</small></h3>
                <p class="ticket-reply">{{ generated.reply.review }}</p>
              </template>
              <h3>给买家的回复草稿</h3>
              <p class="ticket-reply">{{ generated.reply.draft }}</p>
              <details v-if="generated.reply.sources.length"><summary class="support-button small">引用资料（{{ generated.reply.sources.length }}）</summary>
                <p v-for="source in generated.reply.sources" :key="source.chunk_id">{{ source.title }} · v{{ source.version }} · 片段 {{ source.position }}</p>
              </details>
              <Button size="sm" variant="outline" :disabled="Boolean(insertionHint) || pending" @click="insertGenerated">填入回复框</Button>
              <p v-if="insertionHint" class="muted">{{ insertionHint }}</p>
            </section>
            <template v-if="suggestedReply">
              <h3>驿站反馈模板</h3>
              <p class="ticket-reply">{{ suggestedReply }}</p>
              <Button size="sm" :disabled="!draftReady || pending || Boolean(draft.trim())" @click="useSuggestedReply">填入回复框</Button>
              <p v-if="draft.trim()" class="muted">回复框已有内容，可在回复框内继续编辑。</p>
            </template>
          </template>
        </div>
      </aside>
      </Transition>
      </Teleport>
      <DialogPortal to=".staff-shell">
        <DialogOverlay />
        <DialogContent class="ticket-assistant-drawer" :aria-describedby="undefined">
          <div ref="assistantDrawerHost" class="ticket-assistant-drawer-content" />
        </DialogContent>
      </DialogPortal>
      </DialogRoot>
    </div>
    </div>
  </article>
  <InvestigationDialog v-if="investigationOpen && ticket?.investigation_id" nested
    :ticket-id="id" @close="investigationOpen = false" />
  <SupportDialog v-if="publishPreview" :title="publishPreview.action === 'close' ? '确认关闭工单' : '确认发布回复'"
    :close-label="publishAttempt ? '稍后查看' : '返回编辑'" @close="closePublishPreview">
    <div class="publish-preview">
      <p>发布后状态 <strong>{{ replyTargetStatus[publishPreview.action] }}</strong>
        <small v-if="publishPreview.currentStatus === replyTargetStatus[publishPreview.action]" class="muted">（保持当前状态）</small>
      </p>
      <div>
        <h3>以下内容买家可见</h3>
        <p class="ticket-reply publish-preview-message">{{ publishPreview.text }}</p>
      </div>
      <p v-if="publishPreview.action === 'close'">关闭后将结束本次处理。买家如有异议，可申请重新开启。</p>
      <section v-if="publishPreview.followUps.length" class="draft-review" aria-labelledby="close-follow-ups">
        <h3 id="close-follow-ups">还有 {{ publishPreview.followUps.length }} 项未完成跟进</h3>
        <ul class="close-follow-up-list">
          <li v-for="item in publishPreview.followUps" :key="item.key">{{ item.text }}</li>
        </ul>
        <div class="resource-fields">
          <Button type="button" variant="outline" size="sm" :disabled="pending || Boolean(publishAttempt)" @click="showPendingFollowUps">返回跟进并逐项完成</Button>
          <StaffSelect v-model="followUpResolution" label="剩余待办处理方式" placeholder="请选择处理方式"
            :options="followUpResolutionOptions" :disabled="pending || Boolean(publishAttempt)" />
          <label v-if="followUpResolution">处理说明（仅客服可见）
            <textarea v-model="followUpReason" rows="3" maxlength="1000" :disabled="pending || Boolean(publishAttempt)"></textarea>
          </label>
        </div>
      </section>
      <p v-if="publishError" role="alert">{{ publishError }}</p>
    </div>
    <template #actions>
      <Button type="button" :disabled="!canConfirmPublish" @click="request('feedback')">
        {{ pending ? '正在提交…' : publishAttempt ? '重试并查看回执' : publishPreview.action === 'close' ? '确认发布并关闭' : '确认发布' }}
      </Button>
    </template>
  </SupportDialog>
</template>

<style scoped>
select,textarea { display:block; width:100%; margin-top:6px; padding:10px; font:inherit;
  border:1px solid var(--line); border-radius:8px; color:inherit; background:white; }
textarea { resize:vertical; }
.buyer-update-title { margin-top: 16px; font-size: 14px; }
.evidence-heading { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 16px; }
.evidence-review { margin: 16px 0; padding-top: 12px; border-top: 1px solid var(--line); }
.evidence-review h3 { font-size: 15px; }
.evidence-review dd ul { margin: 0; padding-left: 18px; }
.damage-statements .ticket-reply { margin: 2px 0 8px; }
.evidence-review > button { margin-top: 8px; }
.draft-review { padding: 10px 12px; border: 1px solid var(--line); border-radius: 8px; }
.draft-review p { margin: 0 0 8px; }
.publish-preview { display: grid; gap: 12px; }
.publish-preview :is(h3, p) { margin: 0; }
.publish-preview .publish-preview-message { margin-top: 6px; padding: 10px 12px; border: 1px solid var(--line); border-radius: 8px; }
.close-follow-up-list { padding-left: 20px; margin: 8px 0 12px; overflow-wrap: anywhere; }
.staff-follow-up-count {
  display: inline-block;
  margin-inline-start: 5px;
  padding: 1px 6px;
  border-radius: 4px;
  background: #fff2d2;
  color: #79480b;
  font-size: 12px;
}
.ticket-assistant-drawer {
  position: fixed;
  z-index: 101;
  inset-block: 0;
  inset-inline-end: 0;
  inline-size: min(440px, calc(100% - 16px));
  background: #f7f4fc;
  box-shadow: -12px 0 36px #22213d26;
}
.ticket-assistant-drawer[data-state='open'] { animation: ticket-assistant-slide 220ms var(--staff-enter); }
.ticket-assistant-drawer[data-state='closed'] { animation: ticket-assistant-slide 180ms ease-in reverse; }
.ticket-assistant-drawer-content { height: 100%; }
.ticket-assistant-drawer .staff-assistant {
  position: static;
  display: flex;
  flex-direction: column;
  max-height: 100%;
  width: 100%;
  border: 0;
  border-radius: 0;
  box-shadow: none;
}
.ticket-assistant-drawer .support-card-head {
  flex: none;
  padding-top: max(12px, env(safe-area-inset-top));
}
.ticket-assistant-drawer .support-card-head button { min-width: 44px; min-height: 44px; font-size: 20px; }
.ticket-assistant-drawer .support-assistant-body {
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding-bottom: max(16px, env(safe-area-inset-bottom));
}
@keyframes ticket-assistant-slide { from { transform: translateX(100%); } to { transform: translateX(0); } }
</style>
