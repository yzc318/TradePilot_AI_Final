<script setup lang="ts">
import { aiFallback } from '../utils/aiStatus'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import RuleStatusLabel from '../components/RuleStatusLabel.vue'
import { generateQuote, getQuote, getQuoteHistory, tradeTerms } from '../api/quotes'
import type { QuoteRequest, QuoteResult, QuoteBasis, TradeTerm } from '../api/quotes'
import { useCustomerStore } from '../stores/customer'
import { getCurrentBeijingInput } from '../utils/time'
import samples from '../../fixtures/day13_quotes.json'

const basisLabels: Record<QuoteBasis, string> = {
  HISTORY: '可比成交', DEMO_COST: '示例成本', INSUFFICIENT: '资料不足',
}
const confidenceLabels = { LIMITED: '有限成交依据', DEMO: '演示依据', INSUFFICIENT: '依据不足' }
const targetLabels = { BELOW: '目标价低于参考区间', IN_RANGE: '目标价在参考区间内', ABOVE: '目标价高于参考区间' }
const customers = useCustomerStore()
const form = reactive({
  product: '', market: '', specification: '', quantity: '' as number | '', unit: '件', currency: 'USD',
  trade_term: 'FOB' as TradeTerm, target_price: '', delivery_date: '', notes: '', is_demo: false, use_ai: false,
})
const contactId = ref('')
const contactTime = ref(getCurrentBeijingInput())
const sampleId = ref('')
const creating = ref(false)
const formError = ref('')
const exportStatus = ref('')
let submissionId: string | undefined

const mode = ref<'new' | 'history'>('new')
const draftResult = ref<QuoteResult | null>(null)
const savedResult = ref<QuoteResult | null>(null)
const result = computed(() => mode.value === 'new' ? draftResult.value : savedResult.value)
const history = ref<Awaited<ReturnType<typeof getQuoteHistory>> | null>(null)
const historyLoading = ref(false)
const detailLoading = ref(false)
const historyError = ref('')
const detailError = ref('')
let detailVersion = 0

watch([form, contactId, contactTime], () => {
  submissionId = undefined
  draftResult.value = null
  formError.value = ''
}, { deep: true })
watch(() => result.value?.quote_id, () => { exportStatus.value = '' })
onMounted(() => void customers.loadCustomers())

function fillSample() {
  const sample = samples.find(item => item.id === sampleId.value)
  if (!sample) return
  Object.assign(form, {
    product: sample.product, market: sample.market, specification: sample.specification, quantity: sample.quantity,
    unit: sample.unit, currency: sample.currency, trade_term: sample.trade_term, target_price: sample.target_price,
    delivery_date: sample.delivery_date, notes: '', is_demo: true, use_ai: false,
  })
  contactId.value = customers.getCustomerById(sample.customer_id) ? sample.customer_id : ''
  contactTime.value = sample.beijing_datetime
}

function message(error: unknown, fallback: string) {
  return error instanceof Error ? error.message : fallback
}

async function submit() {
  if (creating.value || typeof form.quantity !== 'number' || form.quantity < 1) return
  if (contactId.value && !contactTime.value) {
    formError.value = '已关联客户，请填写计划联系时间。'
    return
  }
  creating.value = true
  formError.value = ''
  const body: QuoteRequest = {
    ...form, quantity: form.quantity, target_price: form.target_price || null, delivery_date: form.delivery_date || null,
    contact: contactId.value ? { customer_id: contactId.value, beijing_datetime: contactTime.value } : null,
  }
  try {
    submissionId ??= crypto.randomUUID()
    draftResult.value = await generateQuote({ ...body, submission_id: submissionId })
  } catch (error) {
    formError.value = message(error, '报价生成失败，请重试。')
  } finally {
    creating.value = false
  }
}

async function openHistory(page = 1) {
  if (historyLoading.value) return
  mode.value = 'history'
  historyLoading.value = true
  historyError.value = ''
  try {
    history.value = await getQuoteHistory(page)
  } catch (error) {
    historyError.value = message(error, '报价历史读取失败。')
  } finally {
    historyLoading.value = false
  }
}

async function openRecord(id: string) {
  const version = ++detailVersion
  detailLoading.value = true
  detailError.value = ''
  savedResult.value = null
  try {
    const record = await getQuote(id)
    if (version === detailVersion) savedResult.value = record
  } catch (error) {
    if (version === detailVersion) detailError.value = message(error, '这条报价读取失败。')
  } finally {
    if (version === detailVersion) detailLoading.value = false
  }
}

function amount(value: string) {
  const [whole, fraction] = value.split('.')
  const decimals = fraction?.replace(/0+$/, '')
  return whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (decimals ? '.' + decimals : '')
}

function displayTime(value: string) {
  const instant = new Date(value)
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai', dateStyle: 'short', timeStyle: 'short',
  }).format(instant)
}

function link(value: string | null) {
  if (!value) return undefined
  try {
    const url = new URL(value)
    return ['https:', 'http:'].includes(url.protocol) ? url.href : undefined
  } catch {
    return undefined
  }
}

function exportText(record: QuoteResult) {
  const req = record.requirement
  const unit = req.currency + '/' + req.unit
  const lines = [
    req.is_demo ? 'TradePilot 参考报价（演示样本）' : 'TradePilot 参考报价',
    req.product + ' · ' + req.specification, req.market + ' · ' + req.trade_term,
    '数量 ' + req.quantity + ' ' + req.unit, '依据 ' + basisLabels[record.basis], '保存时间 ' + displayTime(record.created_at) + '（北京时间）',
  ]
  if (record.price) {
    lines.push('单价区间 ' + amount(record.price.unit_low) + '–' + amount(record.price.unit_high) + ' ' + unit,
      '建议单价 ' + amount(record.price.unit_recommended) + ' ' + unit,
      '参考总额 ' + amount(record.price.total_recommended) + ' ' + req.currency)
  } else {
    lines.push('资料不足，暂无法提供报价区间。')
  }
  if (req.delivery_date) lines.push('期望交期 ' + req.delivery_date)
  if (record.cost) lines.push('示例成本表 ' + record.cost.source_id + ' · ' + record.cost.updated_on)
  if (record.comparable_orders.length) {
    lines.push('可比成交 ' + record.comparable_orders.map(item => item.closed_on + ' / ' + item.id).join('、'))
  }
  return [...lines, '', record.advice.explanation, record.advice.negotiation, ...record.advice.risks].join('\n')
}

async function copyQuote(record: QuoteResult) {
  try {
    await navigator.clipboard.writeText(exportText(record))
    exportStatus.value = '已复制参考报价。'
  } catch {
    exportStatus.value = '无法访问剪贴板，可以下载文本。'
  }
}

function downloadQuote(record: QuoteResult) {
  const url = URL.createObjectURL(new Blob([exportText(record)], { type: 'text/plain;charset=utf-8' }))
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = record.quote_id + '.txt'
  anchor.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  exportStatus.value = '已发起文本下载。'
}
</script>

<template>
  <div class="quote-page">
    <header class="quote-heading quote-row">
      <h1>智能报价</h1>
      <div class="quote-switch" aria-label="报价视图">
        <button type="button" :aria-pressed="mode === 'new'" :disabled="creating" @click="mode = 'new'">新报价</button>
        <button type="button" :aria-pressed="mode === 'history'" :disabled="creating" @click="openHistory()">报价历史</button>
      </div>
    </header>
    <div class="analysis-workspace">
      <form v-if="mode === 'new'" class="quote-card" @submit.prevent="submit">
        <fieldset :disabled="creating">
          <div class="quote-row">
            <h2>需求录入</h2>
            <select v-model="sampleId" class="field-control quote-samples" aria-label="载入报价样例" @change="fillSample">
              <option value="">载入报价样例</option>
              <option v-for="sample in samples" :key="sample.id" :value="sample.id">{{ sample.label }}</option>
            </select>
          </div>
          <div class="quote-fields">
            <label>产品 <input v-model.trim="form.product" class="field-control" maxlength="80" required placeholder="例如 铝合金支架" /></label>
            <label>规格 <input v-model.trim="form.specification" class="field-control" maxlength="120" required /></label>
            <label>目的地 / 市场 <input v-model.trim="form.market" class="field-control" maxlength="80" required placeholder="例如 德国" /></label>
            <label>数量 <input v-model.number="form.quantity" type="number" class="field-control" min="1" max="1000000000" step="1" required /></label>
            <label>单位 <input v-model.trim="form.unit" class="field-control" maxlength="20" required /></label>
            <label>币种 <input v-model.trim="form.currency" class="field-control" maxlength="3" pattern="[A-Za-z]{3}" required placeholder="USD" /></label>
            <label>贸易条款
              <select v-model="form.trade_term" class="field-control"><option v-for="term in tradeTerms" :key="term">{{ term }}</option></select>
            </label>
            <label>目标单价 <input v-model.trim="form.target_price" class="field-control" inputmode="decimal"
                pattern="[0-9]{1,8}([.][0-9]{1,4})?" placeholder="选填" /></label>
            <label>期望交期 <input v-model="form.delivery_date" type="date" class="field-control" /></label>
          </div>
          <details class="quote-fold">
            <summary>备注、关联客户和生成设置<span v-if="form.use_ai"> · 外部 AI 已开启</span><span v-if="contactId"> · 已关联客户</span></summary>
            <div class="quote-fields quote-optional">
              <label class="quote-wide">备注 <textarea v-model.trim="form.notes" class="field-control" rows="2" maxlength="1500" /></label>
              <label class="quote-wide">关联客户
                <select v-model="contactId" class="field-control" :disabled="customers.loading">
                  <option value="">暂不关联</option>
                  <option v-for="customer in customers.customers" :key="customer.id" :value="customer.id">{{ customer.name }} · {{ customer.city || customer.country }}</option>
                </select>
              </label>
              <p v-if="customers.error" class="form-error quote-wide" role="alert">
                {{ customers.error }} <button type="button" class="quote-link" @click="customers.loadCustomers(true)">重试</button>
              </p>
              <label v-if="contactId" class="quote-wide">计划联系时间（北京时间）
                <input v-model="contactTime" type="datetime-local" class="field-control" />
              </label>
              <label class="quote-check quote-wide"><input v-model="form.use_ai" type="checkbox" /> 使用外部 AI 选择谈判建议</label>
              <small class="quote-meta quote-wide">仅发送依据类别、目标价位置和候选措辞。</small>
            </div>
          </details>
          <div class="quote-row">
            <label class="quote-check"><input v-model="form.is_demo" type="checkbox" /> 使用演示数据</label>
            <button class="button button-primary">{{ creating ? '正在生成…' : '生成并保存' }}</button>
          </div>
          <p v-if="formError" class="form-error" role="alert">{{ formError }}</p>
        </fieldset>
      </form>

      <section v-else class="quote-card quote-history" aria-labelledby="quote-history-title">
        <h2 id="quote-history-title">报价历史</h2>
        <p v-if="historyLoading" class="quote-meta" role="status">正在读取…</p>
        <p v-else-if="historyError" class="form-error" role="alert">{{ historyError }} <button type="button" class="quote-link" @click="openHistory(history?.page)">重试</button></p>
        <p v-else-if="!history?.items.length" class="quote-meta">暂无已保存报价。</p>
        <ul v-else>
          <li v-for="item in history.items" :key="item.quote_id">
            <button type="button" :aria-pressed="savedResult?.quote_id === item.quote_id" @click="openRecord(item.quote_id)">
              <strong>{{ item.product }} · {{ item.market }}</strong>
              <small>{{ item.is_demo ? '演示 · ' : '' }}{{ basisLabels[item.basis] }} · {{ displayTime(item.created_at) }}</small>
            </button>
          </li>
        </ul>
        <div v-if="history && history.total > history.page_size" class="quote-row">
          <button type="button" class="button button-secondary" :disabled="historyLoading || history.page === 1" @click="openHistory(history.page - 1)">上一页</button>
          <span class="quote-meta">{{ history.page }} / {{ Math.ceil(history.total / history.page_size) }}</span>
          <button type="button" class="button button-secondary" :disabled="historyLoading || history.page * history.page_size >= history.total" @click="openHistory(history.page + 1)">下一页</button>
        </div>
      </section>

      <div class="analysis-stage quote-results" aria-live="polite">
        <section v-if="!result" class="quote-card">
          <h2>报价结果</h2>
          <p v-if="detailError && mode === 'history'" class="form-error" role="alert">{{ detailError }}</p>
          <p v-else class="quote-meta">{{ creating || (mode === 'history' && detailLoading)
            ? '正在读取报价…' : mode === 'new' ? '生成后可查看参考区间、报价依据和谈判建议。' : '选择一笔历史报价查看。' }}</p>
        </section>
        <template v-else>
          <section class="quote-card">
            <div class="quote-row">
              <h2>{{ result.requirement.product }}</h2>
              <span class="quote-meta">{{ result.requirement.is_demo ? '演示报价 · ' : '' }}已保存</span>
            </div>
            <p class="quote-meta">{{ result.requirement.specification }} · {{ result.requirement.market }} · {{ result.requirement.trade_term }}
              · {{ result.requirement.quantity }} {{ result.requirement.unit }}</p>
            <dl v-if="result.price" class="analysis-facts quote-prices">
              <div><dt>建议单价</dt><dd>{{ amount(result.price.unit_recommended) }} <small>{{ result.requirement.currency }}/{{ result.requirement.unit }}</small></dd></div>
              <div><dt>参考单价区间</dt><dd>{{ amount(result.price.unit_low) }}–{{ amount(result.price.unit_high) }} <small>{{ result.requirement.currency }}/{{ result.requirement.unit }}</small></dd></div>
              <div><dt>参考总额</dt><dd>{{ amount(result.price.total_recommended) }} <small>{{ result.requirement.currency }}</small></dd></div>
            </dl>
            <p v-else class="quote-insufficient">可比资料不足，暂无法给出报价区间。</p>
            <p class="quote-meta">{{ basisLabels[result.basis] }} · {{ confidenceLabels[result.confidence] }}
              <span v-if="result.price?.target_position"> · {{ targetLabels[result.price.target_position] }}</span>
              <span v-if="result.requirement.delivery_date"> · 期望交期 {{ result.requirement.delivery_date }}</span>
            </p>
            <div class="quote-actions">
              <button type="button" class="button button-secondary" @click="copyQuote(result)">复制结果</button>
              <button type="button" class="button button-secondary" @click="downloadQuote(result)">下载文本</button>
              <span v-if="exportStatus" class="quote-meta" role="status">{{ exportStatus }}</span>
            </div>
          </section>

          <section class="quote-card">
            <h2>依据与谈判建议</h2>
            <p>{{ result.advice.explanation }}</p>
            <p>{{ result.advice.negotiation }}</p>
            <small class="quote-meta">{{ result.advice.generation_source === 'AI' ? 'AI 辅助建议' : result.advice.fallback_code ? aiFallback(result.advice.fallback_code) + '；已使用本地建议' : '本地建议' }}</small>
            <a v-if="result.advice.generation_source === 'AI' || result.advice.fallback_code === 'AI_BAD_OUTPUT'" href="/assets/ai-settings/index.html#diagnostics" target="_blank" rel="noopener" style="font-size:14px;display:inline-block;margin:6px 0;color:#245caa">查看最近直答原文（不扣额度） ↗</a>
            <ul class="quote-risks"><li v-for="risk in result.advice.risks" :key="risk">{{ risk }}</li></ul>
            <div v-if="result.timing" class="quote-timing">
              <div class="quote-timing-title"><strong>联系时机</strong><RuleStatusLabel :status="result.timing.status" /></div>
              <p class="quote-meta">客户当地时间 {{ result.timing.customer_local_datetime.slice(0, 16).replace('T', ' ') }}</p>
              <RouterLink :to="{ name: 'customer-workspace', query: {customer_id: result.timing.customer_id, check_id: result.timing.check_id} }">查看判断依据</RouterLink>
            </div>
            <details v-if="result.cost" class="quote-fold">
              <summary>查看示例成本构成</summary>
              <p class="quote-meta">{{ result.cost.source_id }} · 更新于 {{ result.cost.updated_on }}</p>
              <dl class="quote-breakdown">
                <template v-for="item in result.cost.components" :key="item.label">
                  <dt>{{ item.label }}</dt><dd>{{ amount(item.unit_cost) }} {{ result.requirement.currency }}/{{ result.requirement.unit }}</dd>
                </template>
                <dt>示例总单价成本</dt><dd>{{ amount(result.cost.total_unit_cost) }} {{ result.requirement.currency }}/{{ result.requirement.unit }}</dd>
                <dt>成本加成</dt><dd>{{ Number(result.cost.markup_low) * 100 }}%–{{ Number(result.cost.markup_high) * 100 }}%</dd>
              </dl>
            </details>
            <details v-if="result.comparable_orders.length" class="quote-fold">
              <summary>可比成交 · {{ result.comparable_orders.length }} 条</summary>
              <ul class="quote-references">
                <li v-for="item in result.comparable_orders" :key="item.id">
                  {{ item.closed_on }} · {{ item.quantity }} {{ result.requirement.unit }} · {{ amount(item.unit_price) }} {{ result.requirement.currency }}/{{ result.requirement.unit }}
                  <small>{{ item.id }}</small>
                </li>
              </ul>
            </details>
            <details class="quote-fold">
              <summary>知识库参考 · {{ result.knowledge_refs.length }} 条</summary>
              <p v-if="result.knowledge_status === 'UNAVAILABLE'" class="quote-meta">知识库暂时无法读取，上方仍展示报价与现有依据。</p>
              <p v-else-if="!result.knowledge_refs.length" class="quote-meta">暂无匹配的产品资料。<a href="/assets/knowledge/index.html">打开企业知识库</a></p>
              <ul v-else class="quote-references">
                <li v-for="item in result.knowledge_refs" :key="item.citation_id">
                  <a v-if="link(item.source_url)" :href="link(item.source_url)" target="_blank" rel="noopener noreferrer">{{ item.title }} ↗</a>
                  <strong v-else>{{ item.title }}</strong>
                  <p>{{ item.snippet }}</p>
                  <small>{{ item.source_name }} · 更新于 {{ displayTime(item.updated_at) }}</small>
                </li>
              </ul>
            </details>
            <details v-if="result.requirement.notes" class="quote-fold">
              <summary>原始备注</summary><p class="quote-notes">{{ result.requirement.notes }}</p>
            </details>
          </section>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.quote-row, .quote-actions { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px; }
.quote-actions { justify-content: flex-start; }
.quote-heading { margin-bottom: 18px; }
.quote-heading h1, .quote-card h2 { margin: 0; }
.quote-card { min-width: 0; padding: clamp(14px, 2.4vw, 22px); overflow-wrap: anywhere; }
.quote-results > section + section { border-top: 1px solid var(--line); }
.quote-card p { margin: 8px 0; line-height: 1.55; }
.quote-card .quote-meta, .quote-references small, .quote-history small { color: var(--muted); font-size: var(--type-meta); }
.quote-card a, .quote-link, .quote-fold summary { color: var(--accent-dark); }
.quote-link { font: inherit; padding: 0; border: 0; background: none; text-decoration: underline; cursor: pointer; }
.quote-card fieldset { padding: 0; margin: 0; min-width: 0; border: 0; display: grid; gap: 13px; }
.quote-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; }
.quote-fields label { display: grid; gap: 4px; font-size: var(--type-meta); }
.quote-wide { grid-column: 1 / -1; }
.quote-card textarea { resize: vertical; height: auto; padding: 8px; }
.quote-card .quote-check { display: inline-flex; align-items: center; gap: 6px; font-size: var(--type-meta); }
.quote-card .quote-samples { width: auto; max-width: 100%; font-size: var(--type-meta); }
.quote-fold { margin-top: 9px; padding-top: 8px; border-top: 1px solid var(--line); }
.quote-fold summary { cursor: pointer; }
.quote-optional { margin-top: 10px; }
.quote-switch { display: flex; gap: 3px; padding: 3px; border: 1px solid var(--line); border-radius: 8px; background: var(--paper-light); }
.quote-switch button { border: 0; border-radius: 5px; padding: 7px 11px; background: none; color: var(--muted); font: inherit; cursor: pointer; }
.quote-switch button[aria-pressed=true], .quote-history button[aria-pressed=true] { color: var(--accent-dark); background: var(--paper-muted); }
.quote-prices small { display: block; }
.quote-insufficient { background: var(--paper); padding: 10px; border-radius: 6px; }
.quote-breakdown { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 6px; font-size: var(--type-meta); }
.quote-breakdown dd { margin: 0; }
.quote-references, .quote-risks, .quote-history ul { padding-left: 18px; }
.quote-references li { padding: 4px 0; }
.quote-references small, .quote-history small { display: block; }
.quote-timing { padding: 9px; border-radius: 6px; background: var(--paper); }
.quote-timing-title { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.quote-notes { white-space: pre-wrap; }
.quote-history ul { list-style: none; padding: 0; }
.quote-history li + li { margin-top: 6px; }
.quote-history li button { width: 100%; display: block; text-align: left; background: var(--paper-light); color: var(--ink); padding: 8px; border: 1px solid var(--line); border-radius: 6px; cursor: pointer; font: inherit; }
@media (min-width: 820px) { .quote-fields:not(.quote-optional) { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
</style>
