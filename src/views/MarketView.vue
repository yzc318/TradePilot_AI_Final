<script setup lang="ts">
import { aiFallback } from '../utils/aiStatus'
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { getMarketCalendar, getMarketInsights, getMarketOverview } from '../api/market'
import type { HolidayCalendar, MarketCountry, MarketInsights, Overview } from '../api/market'
import { getCustomerList } from '../api/customer'
import type { Customer } from '../types/customer'
import { getCurrentBeijingInput } from '../utils/time'
import RuleStatusLabel from '../components/RuleStatusLabel.vue'
import { formatExplanation } from '../utils/explanation'

const countries = [
  { id: 'DE', name: '德国' },
  { id: 'US', name: '美国' },
  { id: 'JP', name: '日本' },
] as const
const kinds: Record<HolidayCalendar['items'][number]['kind'], string> = {
  holiday: '公共假日', observed: '补休', bank_closure: '联邦银行休业', public_day: '国民休日',
}
const route = useRoute()
const router = useRouter()
const country = computed<MarketCountry>(() => countries.find(item => item.id === route.query.country)?.id || 'DE')
const profile = ref<Overview | null>(null)
const calendar = ref<HolidayCalendar | null>(null)
const insights = ref<MarketInsights | null>(null)
const fullYear = ref(false)
const useAi = ref(false)
const useZhihu = ref(false)
const marketCustomers = ref<Customer[]>([])
const marketCustomer = ref('')
const contactTime = ref(getCurrentBeijingInput())
const customerLoadError = ref('')
const countryCustomers = computed(() => marketCustomers.value.filter(item => item.country_code === country.value))
async function loadMarketCustomers() {
  try { marketCustomers.value = await getCustomerList(); customerLoadError.value = '' }
  catch { customerLoadError.value = '客户列表暂不可用，可先查询国家情报。' }
}
const year = ref<number>()
const loadingProfile = ref(false)
const loadingCalendar = ref(false)
const loadingInsights = ref(false)
const profileError = ref('')
const calendarError = ref('')
const insightsError = ref('')
let profileVersion = 0
let calendarVersion = 0
let insightsVersion = 0

const upcoming = computed(() => calendar.value?.items.filter(item => item.date >= (profile.value?.reference_date || '')).slice(0, 4) || [])
const visibleHolidays = computed(() => fullYear.value ? calendar.value?.items || [] : upcoming.value)
const nextYear = computed(() => profile.value?.coverage_years.find(value => value > (year.value || 0)))
const displayedRisks = computed(() => {
  const guidance = insights.value?.guidance
  if (!guidance) return []
  const duplicate = guidance.fallback_code ? `外部 AI 未采用（${guidance.fallback_code}），已使用本地建议。` : null
  return guidance.risks.filter(risk => risk !== duplicate)
})
const unavailableMessage = computed(() => {
  const result = insights.value?.references
  if (!result) return ''
  const reason = result.degradation.reason
  if (reason === 'ZHIHU_NOT_REQUESTED') return '未启用外部检索；下方仅为本地演示参考（如有）。'
  if (reason === 'ZHIHU_RATE_LIMIT') return '知乎检索暂时限流，可稍后重试。'
  if (reason === 'ZHIHU_NOT_CONFIGURED' || reason === 'ZHIHU_AUTH_ERROR') return '知乎未授权或授权失效。'
  if (result.degradation.is_degraded) return '知乎暂时无法访问，可稍后重试。'
  if (!result.items.length) return '暂未找到相关知乎经验。'
  return ''
})

function changeCountry(value: MarketCountry) {
  if (value !== country.value) void router.replace({ query: { ...route.query, country: value } })
}

async function loadProfile() {
  const version = ++profileVersion
  ++calendarVersion
  ++insightsVersion
  const selected = country.value
  profile.value = null
  calendar.value = null
  insights.value = null
  year.value = undefined
  profileError.value = ''
  calendarError.value = ''
  insightsError.value = ''
  loadingCalendar.value = false
  loadingInsights.value = false
  loadingProfile.value = true
  useAi.value = false
  marketCustomer.value = ''
  void loadMarketCustomers()
  try {
    const value = await getMarketOverview(selected)
    if (version !== profileVersion) return
    profile.value = value
    const localYear = Number(value.reference_date.slice(0, 4))
    const supportedYear = value.coverage_years.find(covered => covered >= localYear) ?? value.coverage_years.at(-1)
    if (supportedYear) void loadCalendar(supportedYear)
  } catch {
    if (version === profileVersion) profileError.value = '市场概览读取失败，请重试。'
  } finally {
    if (version === profileVersion) loadingProfile.value = false
  }
}

async function loadCalendar(selected: number) {
  const version = ++calendarVersion
  year.value = selected
  fullYear.value = false
  calendar.value = null
  calendarError.value = ''
  loadingCalendar.value = true
  try {
    const value = await getMarketCalendar(country.value, selected)
    if (version === calendarVersion) calendar.value = value
  } catch {
    if (version === calendarVersion) calendarError.value = '商务日历读取失败，请重试。'
  } finally {
    if (version === calendarVersion) loadingCalendar.value = false
  }
}

async function searchInsights() {
  const version = ++insightsVersion
  loadingInsights.value = true
  insightsError.value = ''
  insights.value = null
  try {
    if (marketCustomer.value && !contactTime.value) throw new Error('请选择计划联系时间。')
    const contact = marketCustomer.value ? {customer_id: marketCustomer.value, beijing_datetime: contactTime.value} : null
    const value = await getMarketInsights(country.value, useAi.value, contact, useZhihu.value)
    if (version === insightsVersion) insights.value = value
  } catch (error) {
    if (version === insightsVersion) insightsError.value = error instanceof Error ? error.message : '经验检索未完成，可稍后重试。'
  } finally {
    if (version === insightsVersion) loadingInsights.value = false
  }
}

function secureLink(value: string | null) {
  if (!value) return undefined
  try {
    const url = new URL(value)
    return url.protocol === 'https:' ? url.href : undefined
  } catch {
    return undefined
  }
}

function displayTime(value: string) {
  const time = new Date(value)
  return Number.isNaN(time.valueOf()) ? '时间未提供' : new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai', dateStyle: 'short', timeStyle: 'short',
  }).format(time)
}

watch(country, loadProfile, { immediate: true })
</script>
<template>
  <div class="market-page">
    <header class="market-heading">
      <h1>海外商务情报</h1>
      <div class="market-heading-actions">
        <div class="market-country" aria-label="目标国家">
          <button v-for="item in countries" :key="item.id" type="button" :aria-pressed="item.id === country"
            @click="changeCountry(item.id)">{{ item.name }}</button>
        </div>
        <RouterLink class="market-return" :to="{ name: 'contact-timing' }">返回联系时间</RouterLink>
      </div>
    </header>

    <p v-if="loadingProfile" role="status" class="market-meta">正在读取市场概览…</p>
    <p v-else-if="profileError" role="alert" class="form-error">
      {{ profileError }} <button type="button" class="market-link" @click="loadProfile">重试</button>
    </p>

    <div v-if="profile" class="market-layout">
      <section class="market-card market-query" aria-labelledby="query-title">
        <h2 id="query-title">情报查询</h2>
        <div class="market-query-grid">
          <label class="market-field">
            <span>关联客户（可选）</span>
            <select v-model="marketCustomer" class="field-control" :disabled="loadingInsights">
              <option value="">仅查看国家情报</option>
              <option v-for="item in countryCustomers" :key="item.id" :value="item.id">{{ item.name }} · {{ item.city || item.country }}</option>
            </select>
          </label>
          <label class="market-field">
            <span>计划联系时间（北京时间）</span>
            <input type="datetime-local" v-model="contactTime" class="field-control" :disabled="loadingInsights || !marketCustomer" />
          </label>
          <button type="button" class="button button-primary market-submit" :disabled="loadingInsights" @click="searchInsights">
            {{ loadingInsights ? '正在生成…' : useZhihu ? '检索知乎经验' : '生成情报解读' }}
          </button>
        </div>
        <div class="market-options">
          <label class="market-opt-in"><input v-model="useZhihu" type="checkbox" :disabled="loadingInsights" /><span>启用外部知乎检索（可能消耗额度）</span></label>
          <label class="market-opt-in"><input v-model="useAi" type="checkbox" :disabled="loadingInsights" /><span>同时使用 AI 解读</span></label>
        </div>
        <p v-if="customerLoadError" class="market-meta">{{ customerLoadError }}</p>
        <p v-if="insightsError" class="form-error" role="alert">{{ insightsError }}</p>
      </section>

      <section class="market-card" aria-labelledby="overview-title">
        <h2 id="overview-title">商务日历与沟通经验</h2>
        <p class="market-meta">{{ profile.name }} · {{ profile.calendar_scope }}</p>
        <div class="market-results-grid">
          <section class="market-calendar" aria-labelledby="calendar-title">
            <div class="market-row">
              <h3 id="calendar-title">商务日历</h3>
              <label class="market-year">年份
                <select :value="year" class="field-control"
                  @change="loadCalendar(Number(($event.target as HTMLSelectElement).value))">
                  <option v-for="value in profile.coverage_years" :key="value" :value="value">{{ value }}</option>
                </select>
              </label>
            </div>
            <p v-if="loadingCalendar" class="market-meta" role="status">正在读取商务日历…</p>
            <p v-else-if="calendarError" class="form-error" role="alert">
              {{ calendarError }} <button v-if="year" type="button" class="market-link" @click="loadCalendar(year)">重试</button>
            </p>
            <template v-else-if="calendar">
              <ul v-if="visibleHolidays.length" class="market-dates" :class="{ 'market-dates-full': fullYear }" :aria-label="fullYear ? '全年日历' : '近期日历'">
                <li v-for="item in visibleHolidays" :key="item.date">
                  <time :datetime="item.date">{{ item.date.slice(5).replace('-', '/') }}</time>
                  <div><strong>{{ item.name }}</strong><small v-if="item.nominal_date">原日期 {{ item.nominal_date }}</small></div>
                  <span class="market-kind">{{ kinds[item.kind] }}</span>
                </li>
              </ul>
              <p v-else class="market-meta">所选年份暂无后续日期。
                <button v-if="nextYear" type="button" class="market-link" @click="loadCalendar(nextYear)">看下一年</button>
              </p>
              <button v-if="calendar.items.length > upcoming.length" type="button" class="market-link"
                :aria-expanded="fullYear" @click="fullYear = !fullYear">{{ fullYear ? '仅显示近期' : '查看全年日历' }}</button>
              <p class="market-meta market-source">
                <a :href="calendar.source_url" target="_blank" rel="noopener noreferrer">{{ calendar.source_name }} ↗</a>
                · {{ calendar.year }} 年 · 核对于 {{ calendar.checked_on }}
              </p>
            </template>
          </section>

          <section class="market-experience" aria-labelledby="experience-title">
            <h3 id="experience-title">沟通经验</h3>
            <p>{{ profile.communication_tip }}</p>
            <template v-if="insights">
              <p v-if="unavailableMessage" class="market-meta" role="status">{{ unavailableMessage }}</p>
              <p v-if="insights.references.cache.hit" class="market-meta">知乎缓存结果</p>
              <ul v-if="insights.references.items.length" class="market-references">
                <li v-for="item in insights.references.items" :key="item.entry_id || item.title">
                  <a v-if="!item.is_demo && secureLink(item.source_url)" :href="secureLink(item.source_url)"
                    target="_blank" rel="noopener noreferrer">{{ item.title }} ↗</a>
                  <strong v-else>{{ item.title }}</strong>
                  <p v-if="item.snippet">{{ item.snippet }}</p>
                  <small>{{ item.is_demo ? '本地演示参考' : item.source_name }}
                    · {{ item.published_at ? '发布 ' + displayTime(item.published_at) : '发布时间未提供' }}
                    · 检索 {{ displayTime(item.retrieved_at) }}（北京时间）
                  </small>
                </li>
              </ul>
            </template>
            <p v-else class="market-meta" role="status">{{ loadingInsights ? '正在生成情报解读…' : '生成情报解读后，在这里查看本地参考或已授权检索的知乎经验。' }}</p>
          </section>
        </div>
      </section>

      <section class="market-card market-risk" aria-labelledby="risk-title">
        <div class="market-row">
          <h2 id="risk-title">风险提示与行动建议</h2>
          <span v-if="insights" class="market-meta">
            {{ insights.guidance.generation_source === 'AI' ? 'AI 辅助解读' : '本地建议' }} · {{ displayTime(insights.guidance.generated_at) }}
          </span>
        </div>
        <template v-if="insights">
          <p class="market-meta market-interpretation">{{ formatExplanation(insights.guidance.interpretation) }}</p>
            <a v-if="insights.guidance.generation_source === 'AI' || insights.guidance.fallback_code === 'AI_BAD_OUTPUT'" href="/assets/ai-settings/index.html#diagnostics" target="_blank" rel="noopener" style="font-size:14px;display:inline-block;margin:6px 0;color:#245caa">查看最近直答原文（不扣额度） ↗</a>
          <div class="market-advice-grid">
            <div class="market-advice-left">
              <div v-if="insights.timing" class="market-timing">
                <div class="market-row"><h3>联系时机</h3><RuleStatusLabel :status="insights.timing.status" /></div>
                <p class="market-meta">客户当地：{{ insights.timing.customer_local_datetime }}</p>
                <ul class="market-reasons"><li v-for="reason in insights.timing.reasons" :key="reason">{{ reason }}</li></ul>
                <RouterLink class="market-link" to="/">查看完整联系规则</RouterLink>
              </div>
              <h3>行动建议</h3>
              <ol class="market-advice-list"><li v-for="(action, index) in insights.guidance.communication_advice" :key="index">{{ formatExplanation(action) }}</li></ol>
            </div>
            <section class="market-risk-notes" aria-label="需要核实的事项">
              <h3>需要核实的事项</h3>
              <ul class="market-advice-list"><li v-for="(risk, index) in displayedRisks" :key="index">{{ formatExplanation(risk) }}</li></ul>
            </section>
          </div>
          <p v-if="insights.guidance.fallback_code" class="market-meta market-ai-note" role="status">
            {{ aiFallback(insights.guidance.fallback_code) }}；已使用本地建议
          </p>
        </template>
        <template v-else>
          <p>{{ profile.risk }}</p>
          <p class="market-meta">生成情报解读后，将按所选国家及客户联系规则展示具体行动建议。</p>
        </template>
        <p class="market-meta market-footer">企业营业、贸易政策和合规要求，请向企业或主管机构核实。</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
/* RC7.5 layout revision: align with DealReviewsView's page header,
   full-width cards, 22px padding, 16px grid gaps and blue/white hierarchy. */
.market-heading, .market-heading-actions, .market-row {
  display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:10px;
}
.market-heading { margin-bottom:22px; }
.market-heading-actions { justify-content:flex-end; gap:14px; }
.market-heading h1, .market-card h2, .market-card h3 { margin:0; }
.market-page a, .market-link { color:var(--accent-dark); text-underline-offset:3px; }
.market-return { font-size:var(--type-meta); white-space:nowrap; }
.market-link { border:0; padding:0; background:none; font:inherit; text-decoration:underline; cursor:pointer; }
.market-country { display:flex; gap:3px; padding:3px; border:1px solid var(--line); border-radius:8px; background:var(--paper-light); }
.market-country button { border:0; border-radius:5px; background:transparent; color:var(--muted); padding:6px 12px; font-size:var(--type-meta); cursor:pointer; white-space:nowrap; }
.market-country button[aria-pressed="true"] { color:var(--accent-dark); background:var(--paper-muted); font-weight:700; }
.market-layout { display:grid; gap:16px; }
.market-card { min-width:0; padding:22px; border:1px solid var(--line); border-radius:14px; background:var(--paper-light); overflow-wrap:anywhere; }
.market-card p { margin:8px 0; line-height:1.6; }
.market-card h3 { font-size:var(--type-body); font-weight:700; color:var(--ink); }
.market-meta, .market-year, .market-kind, .market-dates small, .market-references small { color:var(--muted); font-size:var(--type-meta); line-height:1.55; }
.market-query { display:grid; gap:13px; }
.market-query-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)) auto; gap:12px; align-items:end; }
.market-field { display:grid; gap:5px; min-width:0; font-size:var(--type-meta); font-weight:650; }
.market-field input:disabled { opacity:.65; cursor:not-allowed; }
.market-submit { white-space:nowrap; }
.market-options { display:flex; align-items:center; flex-wrap:wrap; gap:9px 22px; }
.market-opt-in { display:inline-flex; align-items:center; gap:7px; color:var(--muted); font-size:var(--type-meta); line-height:1.55; cursor:pointer; }
.market-opt-in input { flex:0 0 auto; width:15px; height:15px; margin:0; accent-color:var(--accent); }
.market-query > p { margin:0; }
.market-results-grid, .market-advice-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px; align-items:start; margin-top:14px; }
.market-calendar, .market-advice-left { min-width:0; }
.market-experience, .market-risk-notes { min-width:0; padding:14px; border-radius:10px; background:var(--paper); }
.market-year { display:inline-flex; gap:7px; align-items:center; }
.market-year select { width:auto; min-width:84px; min-height:34px; }
.market-dates, .market-references { list-style:none; padding:0; margin:10px 0; }
.market-dates li { display:grid; grid-template-columns:54px minmax(0,1fr) auto; align-items:baseline; gap:8px; padding:9px 0; border-top:1px solid var(--line); }
.market-dates time { color:var(--accent-dark); font-variant-numeric:tabular-nums; }
.market-dates small { display:block; }
.market-kind { padding:1px 5px; border-radius:4px; background:var(--paper-muted); text-align:right; }
.market-dates-full { max-height:440px; overflow-y:auto; padding-right:6px; }
.market-source { margin-bottom:0!important; }
.market-references li { padding:11px 0; border-top:1px solid var(--line); }
.market-references li:last-child { padding-bottom:0; }
.market-references strong, .market-references a { font-weight:650; }
.market-references li p { margin:5px 0; }
.market-references small { display:block; margin-top:5px; }
.market-timing { margin:0 0 16px; padding:0 0 14px; border-bottom:1px solid var(--line); }
.market-reasons, .market-advice-list { padding-left:1.35em; margin:9px 0 0; line-height:1.65; }
.market-reasons li, .market-advice-list li { margin:0 0 6px; }
.market-reasons { margin-bottom:9px; }
.market-advice-left > h3 { margin:0; }
.market-risk-notes .market-advice-list { margin-bottom:0; }
.market-interpretation { margin-top:10px!important; }
.market-ai-note, .market-footer { padding-top:10px; border-top:1px solid var(--line); margin:14px 0 0!important; }
@media(max-width:760px){
  .market-heading { align-items:flex-start; }
  .market-heading-actions { justify-content:flex-start; }
  .market-query-grid, .market-results-grid, .market-advice-grid { grid-template-columns:minmax(0,1fr); }
  .market-card { padding:16px; }
  .market-submit { width:100%; }
  .market-options { gap:10px 16px; }
}
@media(max-width:390px){
  .market-dates li { grid-template-columns:44px minmax(0,1fr); }
  .market-kind { grid-column:2; justify-self:start; text-align:left; }
}
</style>
