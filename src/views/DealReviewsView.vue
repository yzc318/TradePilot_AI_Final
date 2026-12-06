<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { http } from '../api/http'
import { getCurrentBeijingInput } from '../utils/time'
import type { ApiResponse } from '../types/time'

interface DealReview {
  product: string
  market: string
  specification: string
  unit: string
  currency: string
  trade_term: string
  closed_on: string
  quantity: number
  unit_price: string
  approach: string
  outcome: string
  is_demo: boolean
}

interface StoredReview extends DealReview {
  id: string
}

const terms = ['EXW', 'FCA', 'FOB', 'CFR', 'CIF', 'CPT', 'CIP', 'DAP', 'DPU', 'DDP', 'FAS']
const sample = { product: '铝合金支架', market: '德国', specification: '100 mm 标准款', unit: '件', currency: 'EUR', trade_term: 'FOB' }
const filters = reactive({ product: sample.product, market: sample.market })
const demo = ref(true)
const editing = ref(false)
const reviews = ref<StoredReview[]>([])
const activeId = ref('')
const loading = ref(false)
const saving = ref(false)
const searchError = ref('')
const saveStatus = ref('')
const saveError = ref('')
const shareDraft = ref('')
const copyStatus = ref('')
let fetchVersion = 0

function newReview() {
  return {
    product: '', market: '', specification: '', unit: '件', currency: 'USD', trade_term: 'FOB',
    closed_on: getCurrentBeijingInput().slice(0, 10), quantity: 1, unit_price: '',
    approach: '', outcome: '',
  }
}

const form = reactive(newReview())
const selected = computed(() => reviews.value.find(review => review.id === activeId.value))
const matches = computed(() => {
  const anchor = selected.value
  if (!anchor) return []
  return reviews.value.filter(review =>
    review.currency === anchor.currency && review.trade_term === anchor.trade_term
    && normalize(review.unit) === normalize(anchor.unit)
    && normalize(review.specification) === normalize(anchor.specification),
  )
})

function normalize(value: string) {
  return value.normalize('NFKC').trim().toLowerCase().replace(/\s+/g, ' ')
}

const months = computed(() => {
  const grouped = new Map<string, number[]>()
  for (const review of matches.value) {
    const month = review.closed_on.slice(0, 7)
    const values = grouped.get(month) ?? []
    values.push(Number(review.unit_price))
    grouped.set(month, values)
  }
  return Array.from(grouped.entries()).sort(([first], [second]) => first.localeCompare(second)).map(([month, values]) => {
    values.sort((a, b) => a - b)
    const middle = Math.floor(values.length / 2)
    const median = values.length % 2 ? values[middle] : (values[middle - 1] + values[middle]) / 2
    return { month, median, count: values.length }
  })
})

const maxMedian = computed(() => Math.max(0, ...months.value.map(month => month.median)))
const number = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 5 })

function unwrap<T>(data: ApiResponse<T>): T {
  if (!data.success || data.data === null) throw new Error(data.error?.message || '操作失败，请重试。')
  return data.data
}

async function search(preferredId = '') {
  const version = ++fetchVersion
  loading.value = true
  searchError.value = ''
  reviews.value = []
  selectReview('')
  try {
    const response = await http.get<ApiResponse<StoredReview[]>>('/deal-reviews', {
      params: {
        is_demo: demo.value,
        product: filters.product.trim(),
        market: filters.market.trim(),
      },
    })
    if (version !== fetchVersion) return
    reviews.value = unwrap(response.data)
    selectReview(reviews.value.find(review => review.id === preferredId)?.id ?? reviews.value[0]?.id ?? '')
  } catch (error) {
    if (version === fetchVersion) searchError.value = error instanceof Error ? error.message : '读取成交经验失败。'
  } finally {
    if (version === fetchVersion) loading.value = false
  }
}

function selectReview(id: string) {
  activeId.value = id
  shareDraft.value = ''
  copyStatus.value = ''
}

function changeDataset(isDemo: boolean) {
  if (demo.value === isDemo || saving.value) return
  demo.value = isDemo
  saveStatus.value = ''
  saveError.value = ''
  if (isDemo) Object.assign(filters, { product: sample.product, market: sample.market })
  if (editing.value) openEditor()
  void search()
}

function openEditor() {
  saveStatus.value = ''
  saveError.value = ''
  Object.assign(form, newReview(), demo.value ? sample : {}, filters)
  editing.value = true
}

async function save() {
  if (saving.value) return
  saving.value = true
  saveStatus.value = ''
  saveError.value = ''
  try {
    const response = await http.post<ApiResponse<StoredReview>>('/deal-reviews', {
      ...form, currency: form.currency.trim().toUpperCase(), is_demo: demo.value,
    })
    const saved = unwrap(response.data)
    Object.assign(filters, { product: saved.product, market: saved.market })
    editing.value = false
    saveStatus.value = '成交复盘已保存。下次用同品类和市场就能找回。'
    await search(saved.id)
  } catch (error) {
    saveError.value = error instanceof Error ? error.message : '保存失败，请重试。'
  } finally {
    saving.value = false
  }
}

function draft() {
  const review = selected.value
  if (!review) return
  const rows = months.value.map(m => `${m.month}：${number.format(m.median)} ${review.currency}/${review.unit}（${m.count} 单）`)
  shareDraft.value = [
    `${review.is_demo ? '【演示样本】' : '【样本观察】'}${review.market}市场的${review.product}成交价观察`,
    '',
    `比较口径：${review.specification}，${review.trade_term}，${review.currency}/${review.unit}，共 ${matches.value.length} 单。`,
    '以下是按月统计的成交单价中位数：',
    ...rows,
    '',
    '样本有限，仅反映这批订单。采购量、交期和包装要求都可能影响单价。',
    '欢迎有类似成交经验的同行补充：在可比的规格和贸易条款下，你观察到哪些变化？',
  ].join('\n')
  copyStatus.value = ''
}

async function copyDraft() {
  try {
    await navigator.clipboard.writeText(shareDraft.value)
    copyStatus.value = '已复制草稿'
  } catch {
    copyStatus.value = '复制失败，请选择草稿文字手动复制。'
  }
}

onMounted(() => { void search() })
</script>

<template>
  <div class="reviews-page">
    <header class="reviews-header">
      <h1>成交经验</h1>
      <div class="dataset" aria-label="数据来源">
        <button type="button" :aria-pressed="demo" :disabled="saving" @click="changeDataset(true)">演示样本</button>
        <button type="button" :aria-pressed="!demo" :disabled="saving" @click="changeDataset(false)">我的记录</button>
      </div>
    </header>
    <div class="reviews-layout">
      <div>
        <form class="review-form" @submit.prevent="search()">
          <h2>查找相似成交</h2>
          <label>品类 <input v-model.trim="filters.product" class="field-control" required maxlength="80" /></label>
          <label>市场 <input v-model.trim="filters.market" class="field-control" required maxlength="80" /></label>
          <div class="review-actions">
            <button class="button button-primary" :disabled="loading || saving">查找经验</button>
            <button class="button button-secondary" type="button" :disabled="saving" @click="editing ? editing = false : openEditor()">
              {{ editing ? '收起复盘' : '记录一单' }}
            </button>
          </div>
        </form>
        <p v-if="saveStatus" class="review-meta" role="status">{{ saveStatus }}</p>
        <form v-if="editing" class="review-form editor" @submit.prevent="save">
          <h2>{{ demo ? '保存演示复盘' : '保存成交复盘' }}</h2>
          <div class="review-fields">
            <label>品类 <input v-model.trim="form.product" class="field-control" required maxlength="80" /></label>
            <label>市场 <input v-model.trim="form.market" class="field-control" required maxlength="80" /></label>
            <label class="full-field">规格 <input v-model.trim="form.specification" class="field-control" required maxlength="120" /></label>
            <label>成交日期 <input v-model="form.closed_on" type="date" class="field-control" required /></label>
            <label>贸易条款 <select v-model="form.trade_term" class="field-control"><option v-for="term in terms" :key="term">{{ term }}</option></select></label>
            <label>成交数量 <input v-model.number="form.quantity" type="number" min="1" class="field-control" required /></label>
            <label>单位 <input v-model.trim="form.unit" class="field-control" maxlength="20" required placeholder="例如 件" /></label>
            <label>成交单价 <input v-model="form.unit_price" type="number" min="0.0001" step="0.0001" class="field-control" required /></label>
            <label>币种 <input v-model.trim="form.currency" class="field-control" pattern="[A-Za-z]{3}" maxlength="3" required placeholder="例如 EUR" /></label>
          </div>
          <label>当时怎么做 <textarea v-model.trim="form.approach" class="field-control" maxlength="1200" rows="2" required /></label>
          <label>最后结果 <textarea v-model.trim="form.outcome" class="field-control" maxlength="1200" rows="2" required /></label>
          <p v-if="saveError" class="form-error" role="alert">{{ saveError }}</p>
          <button class="button button-primary" :disabled="saving">{{ saving ? '保存中…' : '保存复盘' }}</button>
        </form>
      </div>

      <section class="review-results" aria-label="成交经验与价格观察">
        <h2>相似成交</h2>
        <p v-if="loading" class="review-meta" role="status">正在查找…</p>
        <p v-else-if="searchError" class="form-error" role="alert">{{ searchError }}</p>
        <p v-else-if="!selected" class="review-meta">这个品类和市场还没有成交复盘。</p>
        <template v-else>
          <p class="review-meta">同品类、同市场 · {{ demo ? '演示样本' : '我的记录' }}</p>
          <div class="review-results-grid">
            <div>
              <label v-if="reviews.length > 1">选择历史记录
                <select :value="activeId" class="field-control" @change="selectReview(($event.target as HTMLSelectElement).value)">
                  <option v-for="review in reviews" :key="review.id" :value="review.id">{{ review.closed_on }} · {{ review.specification }} · {{ review.quantity }}{{ review.unit }}</option>
                </select>
              </label>
              <dl class="review-notes">
                <dt>上次怎么做</dt>
                <dd>{{ selected.approach }}</dd>
                <dt>最后结果</dt>
                <dd>{{ selected.outcome }}</dd>
              </dl>
            </div>
            <section class="review-prices" aria-labelledby="review-price-title">
              <h3 id="review-price-title">样本成交价</h3>
              <p class="review-meta">{{ selected.specification }} · {{ selected.trade_term }} · {{ selected.currency }}/{{ selected.unit }}</p>
              <ul class="price-series" aria-label="月度成交单价中位数">
                <li v-for="month in months" :key="month.month">
                  <span>{{ month.month }}</span>
                  <span class="price-track" aria-hidden="true"><span :style="{ width: `${month.median / maxMedian * 100}%` }" /></span>
                  <strong>{{ number.format(month.median) }}</strong>
                  <span class="review-meta">{{ month.count }} 单</span>
                </li>
              </ul>
              <p class="review-meta">月度中位数。仅比较同规格、同单位、同币种和同贸易条款的已显示记录。</p>
              <details class="review-share">
                <summary>知乎分享草稿</summary>
                <button type="button" class="button button-secondary" @click="draft">生成知乎分享草稿</button>
                <template v-if="shareDraft">
                  <label class="draft-label">编辑草稿 <textarea v-model="shareDraft" class="field-control" rows="6" /></label>
                  <button type="button" class="button button-secondary" @click="copyDraft">复制草稿</button>
                  <p v-if="copyStatus" class="review-meta" role="status">{{ copyStatus }}</p>
                </template>
              </details>
            </section>
          </div>
        </template>
      </section>
    </div>
  </div>
</template>

<style scoped>
.reviews-header, .review-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
.reviews-header { justify-content: space-between; margin-bottom: 22px; }
.dataset { display: flex; gap: 3px; padding: 3px; border: 1px solid var(--line); border-radius: 8px; background: var(--paper-light); }
.dataset button { border: 0; border-radius: 5px; background: transparent; color: var(--muted); padding: 6px 10px; font-size: var(--type-meta); cursor: pointer; }
.dataset button[aria-pressed="true"] { color: var(--accent-dark); background: var(--paper-muted); font-weight: 700; }
.reviews-layout { display: grid; gap: 16px; }
.review-form { display: grid; gap: 13px; padding: 22px; border: 1px solid var(--line); border-radius: 14px; background: var(--paper-light); }
.review-form:not(.editor) { grid-template-columns: repeat(2, minmax(0, 1fr)) auto; align-items: end; }
.review-form:not(.editor) h2 { grid-column: 1 / -1; }
.editor { margin-top: 16px; }
.reviews-page h2, .reviews-page h3 { margin: 0; }
.reviews-page label { display: grid; gap: 5px; font-size: var(--type-meta); font-weight: 650; }
.review-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.full-field { grid-column: 1 / -1; }
.reviews-page textarea { height: auto; padding: 9px; resize: vertical; }
.review-results { min-width: 0; padding: 22px; border: 1px solid var(--line); border-radius: 14px; background: var(--paper-light); overflow-wrap: anywhere; }
.review-results-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; align-items: start; }
.review-prices { padding: 14px; border-radius: 10px; background: var(--paper); }
.review-meta { color: var(--muted); font-size: var(--type-meta); line-height: 1.55; }
.review-notes { display: grid; gap: 5px; }
.review-notes dt { font-size: var(--type-meta); color: var(--muted); }
.review-notes dd { margin: 0 0 6px; line-height: 1.6; white-space: pre-wrap; }
.review-share { border-top: 1px solid var(--line); padding-top: 10px; margin-top: 12px; }
.review-share summary { color: var(--accent-dark); cursor: pointer; }
.review-share > .button { margin-top: 8px; }
.price-series { padding: 0; list-style: none; font-variant-numeric: tabular-nums; }
.price-series li { display: grid; grid-template-columns: auto minmax(0, 1fr) auto auto; align-items: center; gap: 9px; margin-bottom: 10px; }
.price-track { display: block; height: 8px; border-radius: 12px; background: var(--line); }
.price-track span { display: block; height: 100%; border-radius: inherit; background: var(--accent); }
.draft-label { margin-block: 12px; }
@media (max-width: 760px) {
  .review-form:not(.editor), .review-results-grid { grid-template-columns: minmax(0, 1fr); }
  .review-form, .review-results { padding: 16px; }
}
</style>
