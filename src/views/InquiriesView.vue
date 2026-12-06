<script setup lang="ts">
import { aiFallback } from '../utils/aiStatus'
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import RuleStatusLabel from '../components/RuleStatusLabel.vue'
import { useCustomerStore } from '../stores/customer'
import { getCurrentBeijingInput } from '../utils/time'
import { findInquiryReferences, getInquiries, getInquiry, saveInquiry } from '../api/inquiries'
import type { InquiryDetail, InquiryField, InquiryPage, InquiryTopic } from '../api/inquiries'
import type { ExperienceSearchData } from '../api/day5'
import type { RuleStatus } from '../types/time'
import samples from '../../fixtures/day12_inquiries.json'

const fields: Record<InquiryField, string> = {
  product: '产品', quantity: '数量', delivery: '期望交期',
  price: '目标价或原文报价', specification: '规格', sample: '样品要求',
}
const topics: Record<InquiryTopic, string> = {
  quote: '询价', delivery: '交期', sample: '样品', specification: '规格', general: '一般询盘',
}
const draftNotes: Record<RuleStatus, string> = {
  BLUE: '核对产品和商务条款后再发送。',
  YELLOW: '请先核对联系时段，再使用草稿。',
  RED: '草稿仅供准备，请改期后再联系。',
  UNKNOWN: '请先核实规则依据，再决定是否联系。',
}

const customers = useCustomerStore()
const mode = ref<'new' | 'history'>('new')
const customerId = ref(customers.activeCustomerId)
const original = ref('')
const scheduled = ref(getCurrentBeijingInput())
const useAi = ref(false)
const sampleId = ref('')
const submitting = ref(false)
const submitError = ref('')
const draftResult = ref<InquiryDetail | null>(null)
let submissionId: string | undefined

const historyFilter = ref('')
const page = ref(1)
const history = ref<InquiryPage | null>(null)
const historyLoading = ref(false)
const historyError = ref('')
const savedResult = ref<InquiryDetail | null>(null)
const savedLoading = ref(false)
const savedError = ref('')
let historyVersion = 0
let savedVersion = 0

const activeResult = computed(() => mode.value === 'new' ? draftResult.value : savedResult.value)
const references = ref<ExperienceSearchData | null>(null)
const refsLoading = ref(false)
const refsError = ref('')
const copyStatus = ref('')
let refsVersion = 0

watch([original, customerId, scheduled, useAi], () => {
  submissionId = undefined
  submitError.value = ''
  draftResult.value = null
})
watch(() => activeResult.value?.inquiry_id, () => {
  ++refsVersion
  references.value = null
  refsLoading.value = false
  refsError.value = ''
  copyStatus.value = ''
})

async function loadCustomers(retry = false) {
  await customers.loadCustomers(retry)
  if (!customers.getCustomerById(customerId.value)) customerId.value = customers.customers[0]?.id || ''
}

function fillSample() {
  const sample = samples.find(item => item.id === sampleId.value)
  if (!sample) return
  original.value = sample.original_text
  scheduled.value = sample.beijing_datetime
  useAi.value = false
  customerId.value = customers.getCustomerById(sample.customer_id) ? sample.customer_id : ''
}

function errorText(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback
}

async function submit() {
  if (submitting.value || !customerId.value || !original.value.trim() || !scheduled.value) return
  submitting.value = true
  submitError.value = ''
  try {
    submissionId ??= crypto.randomUUID()
    draftResult.value = await saveInquiry({
      submission_id: submissionId,
      customer_id: customerId.value,
      original_text: original.value.trim(),
      beijing_datetime: scheduled.value,
      use_ai: useAi.value,
    })
  } catch (error) {
    submitError.value = errorText(error, '询盘分析失败，请重试。')
  } finally {
    submitting.value = false
  }
}

async function loadHistory() {
  const version = ++historyVersion
  historyLoading.value = true
  historyError.value = ''
  try {
    const result = await getInquiries(page.value, historyFilter.value)
    if (version === historyVersion) history.value = result
  } catch (error) {
    if (version === historyVersion) historyError.value = errorText(error, '询盘历史读取失败。')
  } finally {
    if (version === historyVersion) historyLoading.value = false
  }
}

function showHistory() {
  mode.value = 'history'
  void loadHistory()
}

function changeHistoryFilter() {
  page.value = 1
  ++savedVersion
  savedResult.value = null
  savedLoading.value = false
  savedError.value = ''
  void loadHistory()
}

function changePage(by: number) {
  page.value += by
  void loadHistory()
}

async function openRecord(id: string) {
  const version = ++savedVersion
  savedResult.value = null
  savedLoading.value = true
  savedError.value = ''
  try {
    const result = await getInquiry(id)
    if (version === savedVersion) savedResult.value = result
  } catch (error) {
    if (version === savedVersion) savedError.value = errorText(error, '这条询盘读取失败。')
  } finally {
    if (version === savedVersion) savedLoading.value = false
  }
}

async function copyReply(reply: string) {
  try {
    await navigator.clipboard.writeText(reply)
    copyStatus.value = '已复制草稿'
  } catch {
    copyStatus.value = '无法访问剪贴板，请选中草稿复制。'
  }
}

async function searchReferences(topic: InquiryTopic) {
  const version = ++refsVersion
  refsLoading.value = true
  refsError.value = ''
  try {
    const result = await findInquiryReferences(topic)
    if (version === refsVersion) references.value = result
  } catch (error) {
    if (version === refsVersion) refsError.value = errorText(error, '经验参考读取失败，请重试。')
  } finally {
    if (version === refsVersion) refsLoading.value = false
  }
}

function timeText(value: unknown) {
  return typeof value === 'string' ? value.slice(0, 16).replace('T', ' ').replaceAll('-', '/') : '—'
}

function referenceLink(value: string | null) {
  return value && /^https?:\/\/[^ ]+$/i.test(value) ? value : undefined
}

onMounted(() => void loadCustomers())
</script>

<template>
  <div class="inquiries">
    <header class="inquiry-header">
      <h1>AI 智能询盘</h1>
      <div class="inquiry-switch" aria-label="询盘视图">
        <button type="button" :aria-pressed="mode === 'new'" :disabled="submitting" @click="mode = 'new'">新询盘</button>
        <button type="button" :aria-pressed="mode === 'history'" :disabled="submitting" @click="showHistory">询盘历史</button>
      </div>
    </header>

    <div class="analysis-workspace">
      <form v-if="mode === 'new'" class="inquiry-card" @submit.prevent="submit">
        <fieldset :disabled="submitting">
          <div class="inquiry-row">
            <h2>录入询盘</h2>
            <select v-model="sampleId" class="field-control inquiry-samples" aria-label="载入演示样例"
              :disabled="customers.loading || !customers.customers.length" @change="fillSample">
              <option value="">载入演示样例</option>
              <option v-for="sample in samples" :key="sample.id" :value="sample.id">{{ sample.label }}</option>
            </select>
          </div>
          <div class="inquiry-entry">
            <div class="inquiry-source-text">
              <label>询盘原文
                <textarea v-model="original" class="field-control" rows="6" required maxlength="5000"
                  placeholder="粘贴邮件、聊天消息或客户对产品的要求…" />
              </label>
              <p class="inquiry-meta inquiry-counter">{{ original.length }} / 5000</p>
            </div>
            <div class="inquiry-entry-options">
              <label>关联客户
                <select v-model="customerId" class="field-control" :disabled="customers.loading || !customers.customers.length" required>
                  <option value="" disabled>{{ customers.loading ? '正在加载客户…' : '选择客户' }}</option>
                  <option v-for="customer in customers.customers" :key="customer.id" :value="customer.id">{{ customer.name }} · {{ customer.city || customer.country }}</option>
                </select>
              </label>
              <p v-if="customers.error" class="form-error" role="alert">
                {{ customers.error }} <button type="button" class="inquiry-link" @click="loadCustomers(true)">重试</button>
              </p>
              <p v-else-if="!customers.loading && !customers.customers.length" class="inquiry-meta">
                暂无客户。<RouterLink to="/customers">添加客户</RouterLink>
              </p>
              <label><span>计划回复时间 <small class="inquiry-meta">北京时间</small></span>
                <input v-model="scheduled" type="datetime-local" class="field-control" required />
              </label>
              <div class="inquiry-submit">
                <button class="button button-primary" :disabled="!original.trim() || !customerId || !scheduled">
                  {{ submitting ? '正在分析…' : '分析并保存' }}
                </button>
              </div>
              <details class="inquiry-options">
                <summary>生成设置<span v-if="useAi"> · 外部 AI 已开启</span></summary>
                <label class="inquiry-ai">
                  <input v-model="useAi" type="checkbox" />
                  <span>使用外部 AI 调整措辞 <small>仅发送询盘类型、待确认字段名和候选措辞。</small></span>
                </label>
              </details>
            </div>
          </div>
          <p v-if="submitError" class="form-error" role="alert">{{ submitError }}</p>
        </fieldset>
      </form>

      <section v-else class="inquiry-card inquiry-history" aria-labelledby="inquiry-history-title">
        <div class="inquiry-row">
          <h2 id="inquiry-history-title">询盘历史</h2>
          <select v-model="historyFilter" class="field-control inquiry-samples" aria-label="按客户筛选" @change="changeHistoryFilter">
            <option value="">全部客户</option>
            <option v-for="customer in customers.customers" :key="customer.id" :value="customer.id">{{ customer.name }}</option>
          </select>
        </div>
        <p v-if="historyLoading" class="inquiry-meta" role="status">正在读取历史…</p>
        <p v-else-if="historyError" class="form-error" role="alert">
          {{ historyError }} <button type="button" class="inquiry-link" @click="loadHistory">重试</button>
        </p>
        <p v-else-if="!history?.items.length" class="inquiry-meta">暂无询盘记录。</p>
        <div v-else class="inquiry-history-list">
          <button v-for="item in history.items" :key="item.inquiry_id" type="button" class="inquiry-history-item"
            :aria-pressed="savedResult?.inquiry_id === item.inquiry_id" @click="openRecord(item.inquiry_id)">
            <strong>{{ item.product || '产品待确认' }}</strong>
            <small>{{ item.customer_name }} · {{ timeText(item.created_at) }} UTC</small>
          </button>
        </div>
        <div v-if="history && history.total > history.page_size" class="inquiry-row inquiry-page-controls">
          <button type="button" class="button button-secondary" :disabled="page === 1 || historyLoading" @click="changePage(-1)">上一页</button>
          <span class="inquiry-meta">{{ page }} / {{ Math.ceil(history.total / history.page_size) }}</span>
          <button type="button" class="button button-secondary" :disabled="page * history.page_size >= history.total || historyLoading" @click="changePage(1)">下一页</button>
        </div>
      </section>

      <div class="analysis-stage inquiry-results" aria-live="polite">
        <section v-if="!activeResult" class="inquiry-card inquiry-result-wide">
          <h2>询盘分析</h2>
          <p v-if="mode === 'history' && savedError" class="form-error" role="alert">{{ savedError }}</p>
          <p v-else class="inquiry-meta">
            {{ submitting || (mode === 'history' && savedLoading) ? '正在读取结果…' : mode === 'new' ? '分析后会在这里显示需求、联系时机和回复草稿。' : '选择一条历史记录查看。' }}
          </p>
        </section>

        <template v-else>
          <section class="inquiry-card inquiry-result-wide">
            <div class="inquiry-row">
              <h2>核心需求</h2>
              <span class="inquiry-meta">{{ mode === 'new' ? '已保存' : activeResult.customer_name }}</span>
            </div>
            <p class="inquiry-topics">{{ activeResult.analysis.topics.map(topic => topics[topic]).join(' · ') }}</p>
            <p v-if="activeResult.analysis.summary" class="inquiry-meta">{{ activeResult.analysis.summary }}</p>
            <dl class="analysis-facts">
              <div v-for="(value, field) in activeResult.analysis.fields" :key="field">
                <dt>{{ fields[field] }}</dt>
                <dd>{{ value || (activeResult.analysis.pending.includes(field) ? '待确认' : '未提及') }}</dd>
              </div>
            </dl>
            <p v-if="activeResult.analysis.pending.length" class="inquiry-meta">
              待确认 · {{ activeResult.analysis.pending.map(field => fields[field]).join('、') }}
            </p>
            <details v-if="mode === 'history'" class="inquiry-fold">
              <summary>询盘原文</summary>
              <p class="inquiry-original">{{ activeResult.original_text }}</p>
            </details>
          </section>

          <section class="inquiry-card">
            <div class="inquiry-row">
              <h2>联系时机</h2>
              <RuleStatusLabel :status="activeResult.timing.status" />
            </div>
            <p class="inquiry-meta">{{ activeResult.customer_name }} 当地时间 · {{ timeText(activeResult.timing.customer_local_datetime) }}</p>
            <ul v-if="activeResult.timing.reasons.length" class="inquiry-bullets">
              <li v-for="reason in activeResult.timing.reasons" :key="reason">{{ reason }}</li>
            </ul>
            <details v-if="activeResult.timing.recommended_windows.length" class="inquiry-fold">
              <summary>推荐时段 · 客户当地时间</summary>
              <ul class="inquiry-bullets">
                <li v-for="(window, index) in activeResult.timing.recommended_windows" :key="index">
                  {{ timeText(window.customer_local_start || window.start_at) }} 至 {{ timeText(window.customer_local_end || window.end_at) }}
                </li>
              </ul>
            </details>
            <p v-else-if="activeResult.timing.window_unavailable_reason" class="inquiry-meta">{{ activeResult.timing.window_unavailable_reason }}</p>
          </section>

          <section class="inquiry-card">
            <div class="inquiry-row">
              <h2>回复草稿</h2>
              <button type="button" class="button button-secondary" @click="copyReply(activeResult.analysis.reply)">复制草稿</button>
            </div>
            <p class="inquiry-meta">
              {{ activeResult.analysis.generation_source === 'AI' ? 'AI 辅助措辞' : activeResult.analysis.fallback_code ? aiFallback(activeResult.analysis.fallback_code) + '；已使用本地模板' : '本地模板' }}
              · {{ draftNotes[activeResult.timing.status] }}
            </p>
            <a v-if="activeResult.analysis.generation_source === 'AI' || activeResult.analysis.fallback_code === 'AI_BAD_OUTPUT'" href="/assets/ai-settings/index.html#diagnostics" target="_blank" rel="noopener" style="font-size:14px;display:inline-block;margin:6px 0;color:#245caa">查看最近直答原文（不扣额度） ↗</a>
            <p class="inquiry-draft">{{ activeResult.analysis.reply }}</p>
            <div v-if="activeResult.analysis.cautions?.length" class="inquiry-meta">
              <strong>内部核对事项（不随草稿复制）</strong>
              <ul><li v-for="item in activeResult.analysis.cautions" :key="item">{{ item }}</li></ul>
            </div>
            <p v-if="copyStatus" class="inquiry-meta" role="status">{{ copyStatus }}</p>
          </section>

          <details class="inquiry-card inquiry-references inquiry-result-wide" :key="activeResult.inquiry_id">
            <summary>参考资料</summary>
            <details v-if="activeResult.analysis.knowledge_refs.length" class="inquiry-fold">
              <summary>企业知识库 · {{ activeResult.analysis.knowledge_refs.length }} 条</summary>
              <article v-for="item in activeResult.analysis.knowledge_refs" :key="item.citation_id" class="inquiry-source">
                <strong>{{ item.title }}</strong>
                <small>{{ item.source_name }}{{ item.is_demo ? ' · 演示资料' : '' }}</small>
                <p>{{ item.snippet }}</p>
              </article>
            </details>
            <p v-else class="inquiry-meta">企业知识库暂无匹配资料。<a href="/assets/knowledge/index.html">查看知识库</a></p>
            <button type="button" class="inquiry-link" :disabled="refsLoading" @click="searchReferences(activeResult.analysis.topics[0] || 'general')">
              {{ refsLoading ? '正在查找…' : '查找知乎经验' }}
            </button>
            <p v-if="refsError" class="form-error" role="alert">{{ refsError }}</p>
            <template v-if="references">
              <p v-if="references.degradation.is_degraded" class="inquiry-meta">未能获取知乎检索结果。</p>
              <p v-if="!references.items.length" class="inquiry-meta">暂无相关经验。</p>
              <ul v-else class="inquiry-bullets">
                <li v-for="item in references.items" :key="item.entry_id || item.title">
                  <a v-if="!item.is_demo && referenceLink(item.source_url)" :href="referenceLink(item.source_url)"
                    target="_blank" rel="noopener noreferrer">{{ item.title }}</a>
                  <span v-else>{{ item.title }} <small v-if="item.is_demo">· 本地演示</small></span>
                </li>
              </ul>
            </template>
          </details>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.inquiry-header, .inquiry-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }
.inquiry-header { margin-bottom: 18px; }
.inquiry-header h1, .inquiry-card h2 { margin: 0; }
.inquiry-meta, .inquiry-source small, .inquiry-history-item small { color: var(--muted); font-size: var(--type-meta); }
.inquiry-meta { margin: 6px 0; }
.inquiry-switch { display: flex; gap: 3px; padding: 3px; border: 1px solid var(--line); border-radius: 8px; background: var(--paper-light); }
.inquiry-switch button { padding: 6px 10px; border: 0; border-radius: 5px; background: transparent; color: var(--muted); font: inherit; cursor: pointer; }
.inquiry-switch [aria-pressed="true"] { color: var(--accent-dark); background: var(--paper-muted); font-weight: 700; }
.inquiry-card { min-width: 0; padding: clamp(14px, 2.4vw, 22px); overflow-wrap: anywhere; }
.inquiry-entry { display: grid; grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr); align-items: start; gap: 14px 20px; }
.inquiry-entry-options { display: grid; gap: 9px; }
.inquiry-results { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.inquiry-result-wide { grid-column: 1 / -1; }
.inquiry-results > .inquiry-card:not(:first-child) { border-top: 1px solid var(--line); }
.inquiry-card fieldset { display: grid; gap: 14px; padding: 0; margin: 0; border: 0; min-width: 0; }
.inquiry-card label { display: grid; gap: 6px; color: var(--ink); font-size: var(--type-body); font-weight: 650; }
.inquiry-card label .inquiry-meta { margin: 0; font-weight: 400; }
.inquiry-card .field-control { min-height: 42px; }
.inquiry-card .inquiry-samples { width: auto; max-width: 100%; font-size: var(--type-meta); }
.inquiry-card textarea { height: auto; resize: vertical; padding-block: 10px; line-height: 1.55; }
.inquiry-counter { margin: 4px 0 0; text-align: right; }
.inquiry-card .inquiry-ai { display: flex; align-items: baseline; gap: 8px; font-weight: 400; }
.inquiry-ai small { display: block; color: var(--muted); }
.inquiry-submit { display: flex; justify-content: flex-end; }
.inquiry-options { font-size: var(--type-meta); }
.inquiry-options summary, .inquiry-references > summary { cursor: pointer; }
.inquiry-options .inquiry-ai { margin-top: 8px; font-size: var(--type-meta); }
.inquiry-references > summary { font-weight: 650; }
.inquiry-references > .inquiry-link { margin-top: 8px; }
.inquiry-topics { margin: 10px 0; font-weight: 700; }
.inquiry-bullets { padding-left: 20px; margin: 8px 0; }
.inquiry-fold { margin-top: 10px; }
.inquiry-fold summary, .inquiry-link, .inquiry-card a { color: var(--accent-dark); cursor: pointer; }
.inquiry-link { border: 0; padding: 0; background: transparent; text-decoration: underline; font: inherit; }
.inquiry-link:disabled { cursor: wait; opacity: .6; }
.inquiry-draft, .inquiry-original { white-space: pre-wrap; line-height: 1.65; }
.inquiry-draft { padding: 14px; margin: 10px 0 0; border-radius: 8px; background: var(--paper); }
.inquiry-source { padding-block: 8px; border-bottom: 1px solid var(--line); }
.inquiry-source small { display: block; }
.inquiry-source p { margin: 5px 0; white-space: pre-wrap; }
.inquiry-history-list { display: grid; gap: 6px; margin-top: 12px; }
.inquiry-history-item { display: grid; gap: 2px; text-align: left; padding: 10px 12px; border: 1px solid var(--line); border-radius: 7px; color: var(--ink); background: var(--paper-light); font: inherit; cursor: pointer; }
.inquiry-history-item:hover, .inquiry-history-item[aria-pressed="true"] { background: var(--paper-muted); }
.inquiry-page-controls { margin-top: 12px; }
@media (max-width: 720px) { .inquiry-entry, .inquiry-results { grid-template-columns: minmax(0, 1fr); } }
</style>
