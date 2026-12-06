<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import RuleStatusLabel from '../components/RuleStatusLabel.vue'
import { useCustomerStore } from '../stores/customer'
import { getMemory, saveMemory, updateMemory, getHistory, getExplanations, sendFeedback } from '../api/day6'
import type { Memory, MemoryNote, HistoryPage, SavedExplanation } from '../api/day6'
import type { ContactCheckData } from '../types/time'
import { formatExplanation } from '../utils/explanation'

const customers = useCustomerStore()
const route = useRoute()
const router = useRouter()
const requestedCustomer = typeof route.query.customer_id === 'string' ? route.query.customer_id : ''
const customerId = ref(requestedCustomer || customers.activeCustomerId)
const current = computed(() => customers.customers.find(customer => customer.id === customerId.value))
const memory = ref<Memory | null>(null)
const history = ref<HistoryPage | null>(null)
const selected = ref<ContactCheckData | null>(null)
const historyDialog = ref<HTMLDialogElement>()
const feedbackDialog = ref<HTMLDialogElement>()
const archive = ref<HistoryPage | null>(null)
const archiveLoading = ref(false)
const archiveError = ref('')
const explanations = ref<SavedExplanation[]>([])
const detail = ref<HTMLElement>()
const loading = ref(false)
const saving = ref(false)
const feedbackBusy = ref(false)
const memoryFailed = ref(false)
const historyFailed = ref(false)
const loadError = computed(() => [
  memoryFailed.value ? '客户偏好读取失败。' : '',
  historyFailed.value ? '历史记录读取失败。' : '',
].join(''))
const saveError = ref('')
const savedMessage = ref('')
const feedbackMessage = ref('')
const feedbackError = ref('')
const explanationError = ref('')
const explanationLoading = ref(false)
const editorOpen = ref(false)
const editId = ref('')
const text = ref('')
const scope = ref('ALL')
const outcome = ref('UNCLEAR')
const verified = ref(false)
const rating = ref('HELPFUL')
const feedbackType = ref('TIMING_ACCURACY')
const comment = ref('')
let loadVersion = 0
let explanationVersion = 0
let archiveVersion = 0
let displayedCustomerId = ''
let openFeedbackOnEntry = route.query.feedback === '1'

const labels: Record<string, string> = {
  DO_NOT_CONTACT: '禁止联系',
  CONFIRMED_LEAVE: '确认休假',
  ALLOWS_CONTACT: '明确允许联系',
  REQUIRES_RESCHEDULE: '需要改期',
  UNCLEAR: '尚不明确',
}
const scopeLabels: Record<string, string> = { ALL: '所有时段', WEEKEND: '周末', BUSINESS_HOURS: '工作时间' }
const qualityLabels = { verified: '已核实', partial: '部分核实', unknown: '未知' }
const recentHistory = computed(() => history.value?.items.slice(0, 3) ?? [])

function formatTime(value: unknown) {
  return typeof value === 'string' ? value.replace('T', ' ').slice(0, 16) : ''
}

async function load(preferredId = selected.value?.check_id || '') {
  const id = customerId.value
  const version = ++loadVersion
  if (id !== displayedCustomerId) {
    displayedCustomerId = id
    preferredId = ''
    ++explanationVersion
    memory.value = null
    history.value = null
    selected.value = null
    explanations.value = []
    feedbackMessage.value = ''
    feedbackError.value = ''
    explanationError.value = ''
    explanationLoading.value = false
  }
  memoryFailed.value = false
  historyFailed.value = false
  if (!id) {
    loading.value = false
    return
  }
  loading.value = true
  const [memoryResult, historyResult] = await Promise.allSettled([getMemory(id), getHistory(id)])
  if (version !== loadVersion) return
  loading.value = false
  if (memoryResult.status === 'fulfilled') memory.value = memoryResult.value
  else memoryFailed.value = true
  if (historyResult.status === 'fulfilled') {
    history.value = historyResult.value
    const requestedId = preferredId || route.query.check_id
    const retained = selected.value?.check_id === requestedId ? selected.value : null
    const record = history.value.items.find(item => item.check_id === requestedId) ?? retained ?? history.value.items[0]
    if (record && record.check_id !== selected.value?.check_id) void selectRecord(record)
    if (!record) selected.value = null
    if (openFeedbackOnEntry && record?.check_id === route.query.check_id) {
      openFeedbackOnEntry = false
      void nextTick(openFeedback)
    }
  } else {
    historyFailed.value = true
  }
}

async function selectRecord(record: ContactCheckData, reveal = false) {
  if (selected.value?.check_id !== record.check_id) {
    comment.value = ''
    feedbackType.value = 'TIMING_ACCURACY'
    rating.value = 'HELPFUL'
    feedbackMessage.value = ''
    feedbackError.value = ''
  }
  selected.value = record
  explanations.value = []
  explanationError.value = ''
  explanationLoading.value = true
  const version = ++explanationVersion
  if (reveal && window.matchMedia('(max-width: 760px)').matches) {
    void nextTick(() => detail.value?.scrollIntoView({ block: 'start' }))
  }
  try {
    const rows = await getExplanations(record.customer_id, record.check_id)
    if (version === explanationVersion) explanations.value = rows
  } catch {
    if (version === explanationVersion) explanationError.value = '历史解释读取失败。'
  } finally {
    if (version === explanationVersion) explanationLoading.value = false
  }
}

function editNote(note?: MemoryNote) {
  editId.value = note?.note_id ?? ''
  text.value = note?.note_text ?? ''
  scope.value = note?.note_scope ?? 'ALL'
  outcome.value = note?.note_outcome ?? 'UNCLEAR'
  verified.value = false
  saveError.value = ''
  savedMessage.value = ''
  editorOpen.value = true
}

async function save() {
  if (!text.value.trim() || !customerId.value || saving.value) return
  const preferredId = selected.value?.check_id
  saving.value = true
  saveError.value = ''
  savedMessage.value = ''
  try {
    const body = {
      note_text: text.value,
      note_scope: scope.value,
      note_outcome: outcome.value,
      source_type: 'SALES_CONFIRMED',
      verified: verified.value,
    }
    if (editId.value) await updateMemory(customerId.value, editId.value, body)
    else await saveMemory(customerId.value, body)
    editorOpen.value = false
    savedMessage.value = '偏好已保存。重新判断时会使用最新偏好。'
    await load(preferredId)
  } catch (error) {
    saveError.value = error instanceof Error ? error.message : '保存失败，请重试。'
  } finally {
    saving.value = false
  }
}

function recheck() {
  customers.setActiveCustomer(customerId.value)
  void router.push('/')
}

async function feedback() {
  const record = selected.value
  if (!record || feedbackBusy.value) return
  feedbackBusy.value = true
  feedbackMessage.value = ''
  feedbackError.value = ''
  try {
    await sendFeedback({
      customer_id: record.customer_id,
      check_id: record.check_id,
      feedback_type: feedbackType.value,
      rating: rating.value,
      comment: comment.value,
    })
    feedbackMessage.value = '反馈已保存。'
    comment.value = ''
    feedbackDialog.value?.close()
  } catch (error) {
    feedbackError.value = error instanceof Error ? error.message : '反馈提交失败，请重试。'
  } finally {
    feedbackBusy.value = false
  }
}

function openFeedback() {
  if (!selected.value || feedbackBusy.value || feedbackDialog.value?.open) return
  feedbackError.value = ''
  feedbackDialog.value?.showModal()
}

function openArchive() {
  if (!history.value) return
  archive.value = history.value
  archiveError.value = ''
  historyDialog.value?.showModal()
}

async function loadArchive(page: number) {
  const version = ++archiveVersion
  archiveLoading.value = true
  archiveError.value = ''
  try {
    const result = await getHistory(customerId.value, page)
    if (version === archiveVersion) archive.value = result
  } catch {
    if (version === archiveVersion) archiveError.value = '历史记录读取失败，请重试。'
  } finally {
    if (version === archiveVersion) archiveLoading.value = false
  }
}

function resetArchive() {
  ++archiveVersion
  archiveLoading.value = false
}

function selectArchivedRecord(record: ContactCheckData) {
  historyDialog.value?.close()
  void selectRecord(record, true)
  void nextTick(() => detail.value?.focus({ preventScroll: true }))
}

async function loadCustomers(force = false) {
  await customers.loadCustomers(force)
  if (customers.error) return
  if (!customers.customers.some(customer => customer.id === customerId.value)) {
    customerId.value = customers.customers[0]?.id ?? ''
  } else {
    customers.setActiveCustomer(customerId.value)
    await load()
  }
}

watch(customerId, () => {
  resetArchive()
  savedMessage.value = ''
  editorOpen.value = false
  customers.setActiveCustomer(customerId.value)
  void load()
})
onMounted(() => { void loadCustomers() })
</script>

<template>
  <div class="workspace">
    <header class="workspace-header">
      <h1>客户记忆与跟进</h1>
      <div class="workspace-toolbar">
        <label for="workspace-customer">当前客户</label>
        <select id="workspace-customer" v-model="customerId" class="field-control" :disabled="saving || feedbackBusy">
          <option value="" disabled>请选择客户</option>
          <option v-for="customer in customers.customers" :key="customer.id" :value="customer.id">{{ customer.name }} · {{ customer.company }}</option>
        </select>
        <button class="button button-primary" :disabled="!current || loading || saving || feedbackBusy" @click="recheck">重新判断</button>
      </div>
    </header>
    <p v-if="customers.error" class="form-error" role="alert">{{ customers.error }} <button class="text-button" @click="loadCustomers(true)">重新加载客户</button></p>
    <p v-if="loadError" class="form-error" role="alert">{{ loadError }} <button class="text-button" :disabled="saving || feedbackBusy" @click="load()">重试读取</button></p>

    <div class="workspace-columns">
      <section class="workspace-pane workspace-memory" aria-labelledby="memory-title">
        <div class="pane-header">
          <h2 id="memory-title">客户偏好</h2>
          <button class="text-button" :disabled="!current || saving" @click="editNote()">＋ 新增</button>
        </div>
        <p v-if="savedMessage" class="workspace-meta" role="status">{{ savedMessage }}</p>
        <form v-if="editorOpen" class="workspace-editor" @submit.prevent="save">
          <h3>{{ editId ? '修改偏好' : '新增偏好' }}</h3>
          <label>备注原文 <textarea v-model="text" class="field-control" rows="3" maxlength="1000" required :disabled="saving" /></label>
          <label>适用范围
            <select v-model="scope" class="field-control" :disabled="saving">
              <option v-if="!(scope in scopeLabels)" :value="scope">{{ scope }}</option>
              <option v-for="(label, key) in scopeLabels" :key="key" :value="key">{{ label }}</option>
            </select>
          </label>
          <label>联系偏好
            <select v-model="outcome" class="field-control" :disabled="saving">
              <option v-for="(label, key) in labels" :key="key" :value="key">{{ label }}</option>
            </select>
          </label>
          <label class="workspace-confirm"><input v-model="verified" type="checkbox" :disabled="saving" /> 我已人工核对备注</label>
          <div class="workspace-actions">
            <button type="submit" class="button button-primary" :disabled="saving || !text.trim()">{{ saving ? '保存中…' : '保存偏好' }}</button>
            <button type="button" class="text-button" :disabled="saving" @click="editorOpen = false">取消</button>
          </div>
          <p v-if="saveError" class="form-error" role="alert">{{ saveError }}</p>
        </form>
        <p v-if="loading && !memory" class="workspace-meta" role="status">正在读取…</p>
        <p v-else-if="memory && !memory.customer_notes.length" class="workspace-meta">暂无偏好记录。</p>
        <div v-else-if="memory" class="workspace-list">
          <article v-for="note in memory.customer_notes" :key="note.note_id" class="memory-note">
            <div class="pane-header">
              <strong class="memory-preference">{{ labels[note.note_outcome] ?? '尚不明确' }}</strong>
              <button class="text-button" :disabled="saving" @click="editNote(note)">修改</button>
            </div>
            <p class="memory-preference">{{ note.note_text }}</p>
            <small>{{ scopeLabels[note.note_scope] || note.note_scope }} · {{ note.verified ? '人工已核对' : '尚未核对' }}</small>
          </article>
        </div>
        <p v-if="memory?.missing_data.length" class="workspace-meta">
          偏好资料 · {{ qualityLabels[memory.data_quality as keyof typeof qualityLabels] ?? memory.data_quality }}
        </p>
      </section>

      <section class="workspace-pane workspace-history" aria-labelledby="history-title">
        <div class="pane-header">
          <h2 id="history-title">历史判断</h2>
          <span v-if="history" class="workspace-meta">{{ history.total }} 条</span>
        </div>
        <p v-if="loading && !history" class="workspace-meta" role="status">正在读取…</p>
        <p v-else-if="history && !history.items.length && !historyFailed" class="workspace-meta">当前客户暂无历史判断。</p>
        <div v-else-if="history?.items.length" class="workspace-list history-list" :aria-busy="loading">
          <button
            v-for="item in recentHistory"
            :key="item.check_id"
            type="button"
            class="history-item"
            :aria-pressed="selected?.check_id === item.check_id"
            :disabled="loading || saving || feedbackBusy"
            @click="selectRecord(item, true)"
          >
            <span class="history-item-top">
              <RuleStatusLabel :status="item.status" />
              <small v-if="item.is_demo">演示</small>
            </span>
            <span>{{ formatTime(item.customer_local_datetime) }}</span>
          </button>
        </div>
        <button v-if="history && history.total > 3" type="button" class="text-button workspace-more"
          :disabled="loading || saving || feedbackBusy" @click="openArchive">查看全部 {{ history.total }} 条</button>
      </section>

      <section ref="detail" class="workspace-pane workspace-detail" aria-labelledby="detail-title" tabindex="-1">
        <div class="pane-header">
          <h2 id="detail-title">判断依据</h2>
          <button v-if="selected" type="button" class="button button-secondary feedback-launch"
            :disabled="saving || feedbackBusy" @click="openFeedback">提交反馈</button>
        </div>
        <p v-if="!selected" class="workspace-meta">{{ loading ? '正在读取…' : historyFailed ? '历史暂时无法读取。' : '选一条历史记录查看。' }}</p>
        <template v-else>
          <p class="workspace-decision"><RuleStatusLabel :status="selected.status" /></p>
          <p v-if="feedbackMessage" class="workspace-feedback-success" role="status">{{ feedbackMessage }}</p>
          <p class="workspace-meta">客户当地时间 {{ formatTime(selected.customer_local_datetime) }}</p>
          <ul v-if="selected.reasons.length" class="basis-list">
            <li v-for="(reason, index) in selected.reasons" :key="index">{{ reason }}</li>
          </ul>
          <p v-else>{{ formatExplanation(selected.explanation) }}</p>

          <details v-if="selected.recommended_windows.length || selected.window_unavailable_reason" :key="`${selected.check_id}-windows`" class="workspace-fold">
            <summary>推荐联系时间 <span v-if="selected.recommended_windows.length" class="workspace-meta">· {{ selected.recommended_windows.length }} 个</span></summary>
            <ul v-if="selected.recommended_windows.length" class="basis-list">
              <li v-for="(window, index) in selected.recommended_windows" :key="index">
                {{ formatTime(window.customer_local_start || window.start_at) }} → {{ formatTime(window.customer_local_end || window.end_at) }}
              </li>
            </ul>
            <p v-else class="workspace-meta">{{ selected.window_unavailable_reason }}</p>
          </details>

          <details :key="`${selected.check_id}-explanations`" class="workspace-fold">
            <summary>已保存解释</summary>
            <p v-if="explanationLoading" class="workspace-meta">正在读取…</p>
            <p v-else-if="explanationError" class="workspace-meta" role="alert">{{ explanationError }} <button class="text-button" @click="selectRecord(selected)">重试</button></p>
            <p v-else-if="!explanations.length" class="workspace-meta">这条记录还没有保存解释。</p>
            <article v-for="item in explanations" :key="item.explanation_id" class="memory-note">
              <small>{{ item.output.generation_source }} · {{ item.generated_at }}</small>
              <p>{{ formatExplanation(item.output.explanation) }}</p>
              <p v-if="item.output.opening_message">{{ item.output.opening_message }}</p>
            </article>
          </details>


        </template>
      </section>
    </div>
    <dialog ref="historyDialog" class="workspace-dialog" aria-labelledby="archive-title" @close="resetArchive">
      <div class="pane-header">
        <h2 id="archive-title">历史判断</h2>
        <button type="button" class="button button-secondary" @click="historyDialog?.close()">关闭</button>
      </div>
      <p v-if="archiveError" class="form-error" role="alert">{{ archiveError }}</p>
      <p v-if="archiveLoading" class="workspace-meta" role="status">正在读取…</p>
      <div v-if="archive" class="workspace-list history-list archive-list" :aria-busy="archiveLoading">
        <button v-for="item in archive.items" :key="item.check_id" type="button" class="history-item"
          :aria-pressed="selected?.check_id === item.check_id" :disabled="archiveLoading"
          @click="selectArchivedRecord(item)">
          <span class="history-item-top">
            <RuleStatusLabel :status="item.status" />
            <small v-if="item.is_demo">演示</small>
          </span>
          <span>{{ formatTime(item.customer_local_datetime) }}</span>
        </button>
      </div>
      <div v-if="archive && archive.total > archive.page_size" class="workspace-actions workspace-pagination">
        <button type="button" class="button button-secondary" :disabled="archive.page <= 1 || archiveLoading"
          @click="loadArchive(archive.page - 1)">上一页</button>
        <span class="workspace-meta">{{ archive.page }} / {{ Math.ceil(archive.total / archive.page_size) }}</span>
        <button type="button" class="button button-secondary" :disabled="archive.page * archive.page_size >= archive.total || archiveLoading"
          @click="loadArchive(archive.page + 1)">下一页</button>
      </div>
    </dialog>

    <dialog ref="feedbackDialog" class="workspace-dialog" aria-labelledby="feedback-title"
      @cancel="feedbackBusy && $event.preventDefault()">
      <div class="pane-header">
        <h2 id="feedback-title">提交反馈</h2>
        <button type="button" class="button button-secondary" :disabled="feedbackBusy" @click="feedbackDialog?.close()">关闭</button>
      </div>
      <p v-if="selected" class="workspace-meta">客户当地时间 {{ formatTime(selected.customer_local_datetime) }}</p>
      <form class="workspace-editor feedback-editor" @submit.prevent="feedback">
        <label>反馈类型
          <select v-model="feedbackType" class="field-control" :disabled="feedbackBusy">
            <option value="TIMING_ACCURACY">判断准确性</option>
            <option value="CONTACT_RESULT">联系结果</option>
            <option value="DATA_ISSUE">资料问题</option>
          </select>
        </label>
        <label>评价
          <select v-model="rating" class="field-control" :disabled="feedbackBusy">
            <option value="HELPFUL">有帮助</option>
            <option value="NOT_HELPFUL">没有帮助</option>
            <option value="NEUTRAL">暂无法评价</option>
          </select>
        </label>
        <label>补充说明（选填） <textarea v-model="comment" class="field-control" maxlength="2000" rows="2" :disabled="feedbackBusy" /></label>
        <button class="button button-primary" :disabled="feedbackBusy || saving">{{ feedbackBusy ? '提交中…' : '提交并保存反馈' }}</button>
        <p v-if="feedbackError" class="form-error" role="alert">{{ feedbackError }}</p>
      </form>
    </dialog>
  </div>
</template>

<style scoped>
.workspace-header, .workspace-toolbar, .pane-header, .workspace-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}
.workspace-header { justify-content: space-between; margin-bottom: 24px; }
.workspace-toolbar { font-size: var(--type-meta); }
.workspace-toolbar .field-control { width: min(275px, 100%); }
.workspace-columns {
  display: grid;
  align-items: stretch;
  grid-template-columns: minmax(0, .95fr) minmax(0, .9fr) minmax(0, 1.3fr);
  gap: clamp(10px, 1.65vw, 20px);
}
.workspace-pane { min-width: 0; padding: clamp(12px, 1.6vw, 20px); overflow-wrap: anywhere; }
.workspace-memory, .workspace-history { border: 1px solid var(--line); border-radius: 12px; background: var(--paper-light); }
.workspace-detail { border: 1px solid var(--line); border-radius: 12px; background: var(--paper-light); scroll-margin-block: 15px; }
.pane-header { justify-content: space-between; }
.pane-header h2, .workspace-editor h3 { margin: 0; }
.workspace-meta, .memory-note small, .history-item small { color: var(--muted); font-size: var(--type-meta); }
.workspace-list { max-height: min(48dvh, 385px); overflow-y: auto; }
.memory-note { padding: 8px 2px; border-bottom: 1px solid var(--line); }
.memory-note p { margin: 5px 0; white-space: pre-wrap; }
.memory-preference { color: var(--accent-dark); }
.workspace-editor { display: grid; gap: 9px; margin-block: 12px; }
.workspace-editor label { display: grid; gap: 4px; font-size: var(--type-meta); }
.workspace-editor textarea { height: auto; min-height: 58px; padding: 7px 9px; resize: vertical; }
.workspace-editor .workspace-confirm { display: flex; align-items: center; }
.history-list { display: grid; gap: 6px; margin-top: 10px; padding: 3px; }
.history-item {
  display: grid;
  gap: 4px;
  width: 100%;
  text-align: left;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: 7px;
  background: var(--paper-light);
  color: var(--ink);
  font-size: var(--type-meta);
  font-variant-numeric: tabular-nums;
  cursor: pointer;
}
.history-item:hover, .history-item[aria-pressed="true"] { background: var(--paper-muted); border-color: #afc9ed; }
.history-item-top { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.workspace-pagination { justify-content: space-between; margin-top: 8px; gap: 4px; }
.workspace-pagination .button { min-height: 32px; padding-inline: 7px; font-size: var(--type-meta); }
.workspace-more { margin-top: 10px; }
.workspace-decision { margin: 10px 0; }
.workspace-feedback-success { color: #218069; font-size: var(--type-meta); }
.feedback-launch { min-height: 34px; font-size: var(--type-meta); }
.workspace-dialog { width: min(525px, calc(100% - 28px)); max-height: 86dvh; padding: clamp(14px, 3vw, 24px); border: 1px solid var(--line); border-radius: 12px; color: var(--ink); background: var(--paper-light); }
.workspace-dialog::backdrop { background: rgb(16 36 71 / 32%); }
.workspace-dialog .archive-list { max-height: min(53dvh, 480px); }
.basis-list { margin: 8px 0 12px; padding-left: 21px; }
.basis-list li + li { margin-top: 5px; }
.workspace-fold { border-top: 1px solid var(--line); margin-top: 8px; padding-block: 8px 3px; }
.workspace-fold summary { cursor: pointer; }
.workspace-fold p { margin: 7px 0; }
.feedback-editor .button { justify-self: start; }
@media (max-width: 760px) {
  .workspace-columns { grid-template-columns: minmax(0, 1fr); }
  .workspace-list { max-height: min(35dvh, 285px); }
}
</style>
