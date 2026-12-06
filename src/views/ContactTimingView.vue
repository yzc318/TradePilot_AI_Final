<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import RuleStatusLabel from '../components/RuleStatusLabel.vue'
import { useCustomerStore } from '../stores/customer'
import { useTimeCheckStore } from '../stores/timeCheck'
import { convertTime, getTimeConvertError } from '../api/timeConvert'
import { getBeijingTimeInput, getCurrentBeijingInput } from '../utils/time'
import { formatExplanation } from '../utils/explanation'
import { ruleStatusLabels } from '../utils/ruleStatus'
import type { BeijingTimePreset } from '../utils/time'
import type { DstTimeOption, TimeConvertData, TimeCheckRequestPreview } from '../types/time'
import { generateAdvice, searchExperience } from '../api/day5'
import type { AdviceGenerateData, ExperienceItem } from '../api/day5'

const SOURCE_TIMEZONE = 'Asia/Shanghai'

const customerStore = useCustomerStore()
const timeCheckStore = useTimeCheckStore()

const selectedCustomerId = ref(customerStore.activeCustomerId)
const [initialDate, initialTime] = getCurrentBeijingInput().split('T')
const sendDate = ref(initialDate)
const sendTime = ref(initialTime)
const localDateTime = computed(() => sendDate.value && sendTime.value ? `${sendDate.value}T${sendTime.value}` : '')
const timePresets: { key: BeijingTimePreset; label: string }[] = [
  { key: 'now', label: '现在' },
  { key: 'half-hour', label: '30 分钟后' },
  { key: 'tomorrow-morning', label: '明天 09:00' },
]
const presetMenu = ref<HTMLDetailsElement>()
const presetTrigger = ref<HTMLElement>()
const presetChoices = ref<{ key: BeijingTimePreset; label: string; value: string }[]>([])
const selectedUtcOffset = ref<string | null>(null)
const formError = ref('')
const conversionLoading = ref(false)
const conversionError = ref('')
const conversionErrorCode = ref('')
const dstOptions = ref<DstTimeOption[]>([])
const timeConversion = ref<TimeConvertData | null>(null)
const advice = ref<AdviceGenerateData | null>(null)
const adviceLoading = ref(false)
const adviceError = ref('')
const adviceCopyMessage = ref('')
const experienceItems = ref<ExperienceItem[]>([])
const experienceLoading = ref(false)
const experienceError = ref('')
const experienceNotice = ref('')
const experienceFallback = ref(false)
let conversionSequence = 0

const templateExplanation = computed(() => {
  const result = timeCheckStore.result
  if (!result) return ''
  const reason = result.reasons.length ? result.reasons.join('；') : '后端未返回进一步原因。'
  const quality = result.data_quality === 'verified'
    ? '本次规则数据标记为已核实。'
    : result.data_quality === 'partial'
      ? '本次数据仅部分核实。'
      : '本次数据质量为未知，不能据此确认适合联系。'
  const decision = `规则判断为「${ruleStatusLabels[result.status]}」。`
  return `${decision}${reason} ${quality}${result.is_demo ? '这是模拟规则结果，仅用于演示。' : ''}`
})

const displayedExplanation = computed(() =>
  formatExplanation(advice.value?.explanation || timeCheckStore.result?.explanation || '') || templateExplanation.value,
)
const explanationSource = computed(() => advice.value?.generation_source === 'AI'
  ? 'AI 生成说明'
  : advice.value?.generation_source === 'TEMPLATE'
    ? '后端模板说明'
    : '规则字段模板说明')

const selectedCustomer = computed(() =>
  customerStore.customers.find((customer) => customer.id === selectedCustomerId.value),
)
const customerTimezone = computed(() => selectedCustomer.value?.timezone ?? '')

const qualityLabels = { verified: '已核实', partial: '部分核实', unknown: '未知' }
const result = computed(() => timeCheckStore.result)
const customerLocalTime = computed(() => {
  const value = timeConversion.value?.customer_local_datetime
  if (!value) return null
  const [date, time] = value.split('T')
  return { date, time: time.slice(0, 5) }
})
const canCheck = computed(() =>
  Boolean(selectedCustomer.value && timeConversion.value && !conversionLoading.value),
)

function formatTime(value: unknown): string {
  return typeof value === 'string' ? value.replace('T', ' ').slice(0, 16) : ''
}

function experienceLink(item: ExperienceItem): string | undefined {
  if (item.is_demo || !item.source_url) return undefined
  try {
    const url = new URL(item.source_url)
    if (url.protocol === 'https:' || url.protocol === 'http:') return url.href
  } catch {
    return undefined
  }
}

function normalizeLocalDateTime(value: string): string {
  // Browser datetime-local normally returns minute precision; API contract requires seconds.
  return value.length === 16 ? `${value}:00` : value
}

function resetDstOffset() {
  selectedUtcOffset.value = null
}

function previewTimePresets() {
  if (presetMenu.value?.open) return
  const instant = new Date()
  presetChoices.value = timePresets.map(preset => ({
    ...preset,
    value: getBeijingTimeInput(preset.key, instant),
  }))
}

function closePresetMenu(returnFocus = false) {
  if (presetMenu.value) presetMenu.value.open = false
  if (returnFocus) presetTrigger.value?.focus()
}

function dismissPresetMenu(event: FocusEvent) {
  const target = event.relatedTarget
  if (!(target instanceof Node) || !presetMenu.value?.contains(target)) closePresetMenu()
}

function setTimePreset(value: string) {
  const [date, time] = value.split('T')
  sendDate.value = date
  sendTime.value = time
  resetDstOffset()
  closePresetMenu(true)
}

async function loadCustomers() {
  await customerStore.loadCustomers()
  const preferredId = customerStore.activeCustomerId
  const preferredExists = customerStore.customers.some((customer) => customer.id === preferredId)
  if (!preferredExists && customerStore.customers.length > 0) {
    selectedCustomerId.value = customerStore.customers[0].id
  }
  if (selectedCustomerId.value) customerStore.setActiveCustomer(selectedCustomerId.value)
}

async function runTimeCheck() {
  formError.value = ''
  if (!selectedCustomer.value) {
    formError.value = '请先选择一位客户。'
    return
  }
  if (!timeConversion.value) {
    formError.value = '请等待客户当地时间换算完成。'
    return
  }

  const payload: TimeCheckRequestPreview = {
    customer_id: selectedCustomer.value.id,
    scheduled_at: timeConversion.value.scheduled_at,
    source_timezone: timeConversion.value.source_timezone,
    customer_timezone: timeConversion.value.customer_timezone,
  }
  timeCheckStore.setPreview(payload)
  advice.value = null
  adviceError.value = ''
  adviceCopyMessage.value = ''
  experienceItems.value = []
  experienceError.value = ''
  experienceNotice.value = ''
  experienceFallback.value = false
  const sequence = conversionSequence
  await timeCheckStore.runCheck(payload)
  if (sequence === conversionSequence && result.value) await loadSupplementaryContent(result.value)
}

async function loadSupplementaryContent(result: NonNullable<typeof timeCheckStore.result>) {
  const expectedCheck = result.check_id
  adviceLoading.value = true
  experienceLoading.value = true
  await Promise.allSettled([
    generateAdvice(result).then(value => {
      if (timeCheckStore.result?.check_id === expectedCheck) advice.value = value
    }).catch(error => {
      if (timeCheckStore.result?.check_id === expectedCheck) adviceError.value = error instanceof Error ? error.message : 'AI 文案生成失败。'
    }).finally(() => { if (timeCheckStore.result?.check_id === expectedCheck) adviceLoading.value = false }),
    searchExperience(result, selectedCustomer.value).then(value => {
      if (timeCheckStore.result?.check_id !== expectedCheck) return
      experienceItems.value = value.items || []
      experienceFallback.value = value.query_status === 'FALLBACK'
      experienceNotice.value = value.degradation.reason || ''
    }).catch(error => {
      if (timeCheckStore.result?.check_id === expectedCheck) experienceError.value = error instanceof Error ? error.message : '经验检索失败。'
    }).finally(() => { if (timeCheckStore.result?.check_id === expectedCheck) experienceLoading.value = false }),
  ])
}

async function retryAdvice() {
  if (!timeCheckStore.result) return
  const expected = timeCheckStore.result.check_id
  adviceLoading.value = true
  adviceError.value = ''
  try { const value = await generateAdvice(timeCheckStore.result); if(timeCheckStore.result?.check_id === expected) advice.value = value }
  catch (error) { if(timeCheckStore.result?.check_id === expected) adviceError.value = error instanceof Error ? error.message : 'AI 文案生成失败。' }
  finally { if(timeCheckStore.result?.check_id === expected) adviceLoading.value = false }
}

async function retryExperience() {
  if (!timeCheckStore.result) return
  const expected = timeCheckStore.result.check_id
  experienceLoading.value = true
  experienceError.value = ''
  try {
    const result = await searchExperience(timeCheckStore.result, selectedCustomer.value)
    if(timeCheckStore.result?.check_id !== expected) return
    experienceItems.value = result.items || []
    experienceFallback.value = result.query_status === 'FALLBACK'
    experienceNotice.value = result.degradation.reason || ""
  }
  catch (error) { if(timeCheckStore.result?.check_id === expected) experienceError.value = error instanceof Error ? error.message : '经验检索失败。' }
  finally { if(timeCheckStore.result?.check_id === expected) experienceLoading.value = false }
}

async function copyAdvice(value: string) {
  try {
    await navigator.clipboard.writeText(value)
    adviceCopyMessage.value = '已复制'
  } catch {
    adviceCopyMessage.value = '复制失败，请手动复制'
  }
  window.setTimeout(() => { adviceCopyMessage.value = '' }, 2400)
}

// Every change calls the Python time-convert API. The browser only formats the returned values;
// it is not the authority for timezone conversion or DST resolution.
watch(
  [selectedCustomerId, localDateTime, customerTimezone, selectedUtcOffset],
  ([customerId, localInput, targetTimezone, utcOffset], _previous, onCleanup) => {
    const requestSequence = ++conversionSequence
    experienceNotice.value = ''
    experienceFallback.value = false
    adviceLoading.value = false
    experienceLoading.value = false
    if(customerId) customerStore.setActiveCustomer(customerId)
    conversionLoading.value = false
    timeConversion.value = null
    conversionError.value = ''
    conversionErrorCode.value = ''
    dstOptions.value = []
    formError.value = ''
    timeCheckStore.clearPreview()
    advice.value = null
    adviceCopyMessage.value = ''
    adviceError.value = ''
    experienceItems.value = []
    experienceError.value = ''

    if (!customerId || !localInput || !targetTimezone) return

    const timer = window.setTimeout(async () => {
      conversionLoading.value = true
      try {
        const result = await convertTime({
          local_datetime: normalizeLocalDateTime(localInput),
          source_timezone: SOURCE_TIMEZONE,
          customer_timezone: targetTimezone,
          selected_utc_offset: utcOffset || null,
        })
        if (requestSequence !== conversionSequence) return
        timeConversion.value = result
      } catch (error) {
        if (requestSequence !== conversionSequence) return
        const parsedError = getTimeConvertError(error)
        conversionErrorCode.value = parsedError.code
        conversionError.value = parsedError.message
        const options = parsedError.details.options
        if (Array.isArray(options)) dstOptions.value = options as DstTimeOption[]
      } finally {
        if (requestSequence === conversionSequence) conversionLoading.value = false
      }
    }, 280)

    onCleanup(() => window.clearTimeout(timer))
  },
  { immediate: true },
)

onMounted(() => {
  void loadCustomers()
})
</script>

<template>
  <div class="timing-page">
    <div class="timing-input">
      <header class="timing-header">
        <h1>联系时间</h1>
      </header>

      <form class="timing-form" @submit.prevent="runTimeCheck">
        <div v-if="customerStore.loading" class="timing-message" role="status">正在加载客户…</div>
        <div v-else-if="customerStore.error" class="timing-message" role="alert">
          {{ customerStore.error }}
          <button type="button" class="timing-link" @click="loadCustomers">重新加载</button>
        </div>
        <div v-else-if="!customerStore.customers.length" class="timing-message">
          暂无客户。<RouterLink to="/customers" class="timing-link">添加客户</RouterLink>
        </div>
        <div v-else class="timing-fields">
          <div>
            <label class="timing-section-label" for="customer">海外客户</label>
            <select id="customer" v-model="selectedCustomerId" class="field-control" @change="resetDstOffset">
              <option value="" disabled>请选择客户</option>
              <option v-for="customer in customerStore.customers" :key="customer.id" :value="customer.id">
                {{ customer.name }} · {{ customer.city || customer.country }}
              </option>
            </select>
          </div>
          <section class="send-time-group" aria-labelledby="send-time-title">
            <div class="send-time-heading">
              <h2 id="send-time-title" class="timing-section-label">计划发送时间 <span>北京时间</span></h2>
              <details ref="presetMenu" class="preset-menu" @focusout="dismissPresetMenu" @keydown.esc.prevent.stop="closePresetMenu(true)">
                <summary ref="presetTrigger" @click="previewTimePresets">
                  快捷填入 <span class="preset-chevron" aria-hidden="true"></span>
                </summary>
                <div class="preset-panel" role="group" aria-labelledby="preset-hint">
                  <p id="preset-hint" class="preset-hint">按北京时间填入日期和时间</p>
                  <button v-for="preset in presetChoices" :key="preset.key" type="button" @click="setTimePreset(preset.value)">
                    <span>{{ preset.label }}</span>
                    <strong>{{ formatTime(preset.value).replaceAll('-', '/') }}</strong>
                  </button>
                </div>
              </details>
            </div>
            <div class="time-values">
              <div>
                <label for="send-date">日期</label>
                <input id="send-date" v-model="sendDate" type="date" class="field-control" required @input="resetDstOffset" />
              </div>
              <div>
                <label for="send-time">时间</label>
                <input id="send-time" v-model="sendTime" type="time" step="60" class="field-control" required @input="resetDstOffset" />
              </div>
            </div>
          </section>

          <section v-if="selectedCustomer" class="local-time" aria-labelledby="local-time-title">
            <h2 id="local-time-title" class="timing-section-label">
              客户当地时间 <span>{{ customerTimezone }}</span>
            </h2>
            <div class="time-values" aria-live="polite" :aria-busy="conversionLoading">
              <div>
                <label for="local-date">日期</label>
                <input id="local-date" :value="customerLocalTime?.date ?? ''" type="date" class="field-control" readonly tabindex="-1" />
              </div>
              <div>
                <label for="local-time">时间</label>
                <input id="local-time" :value="customerLocalTime?.time ?? ''" type="time" step="60" class="field-control" readonly tabindex="-1" />
              </div>
            </div>
          </section>
        </div>
        <div v-if="conversionLoading" class="timing-message" role="status">正在换算客户当地时间…</div>
        <div v-if="conversionError" class="form-error" role="alert">{{ conversionError }}（{{ conversionErrorCode }}）</div>
        <div v-if="dstOptions.length">
          <label for="dst-offset">请选择重复时刻对应的 UTC 偏移</label>
          <select id="dst-offset" v-model="selectedUtcOffset" class="field-control">
            <option :value="null" disabled>请选择偏移</option>
            <option v-for="option in dstOptions" :key="option.utc_offset" :value="option.utc_offset">{{ option.utc_offset }} · {{ option.utc_datetime }}</option>
          </select>
        </div>
        <div class="timing-actions">
          <button class="button button-primary timing-submit" :disabled="!canCheck || timeCheckStore.loading">
            {{ timeCheckStore.loading ? '判断中…' : '判断联系时机' }}
          </button>
        </div>
        <p v-if="formError" class="form-error" role="alert">{{ formError }}</p>
      </form>
    </div>

    <aside class="timing-output" aria-label="判断结果和参考">
      <section v-if="timeCheckStore.error" class="timing-message form-error" role="alert">{{ timeCheckStore.error }}</section>
      <section v-else-if="result" class="timing-result" :data-status="result.status" aria-labelledby="timing-result-title">
        <div class="timing-result-top">
          <div>
            <p class="timing-section-label timing-kicker">判断结果</p>
            <h2 id="timing-result-title">
              <RuleStatusLabel :status="result.status" />
            </h2>
          </div>
          <span class="timing-quality">{{ result.is_demo ? '演示 · ' : '' }}数据{{ qualityLabels[result.data_quality] }}</span>
        </div>
        <ul v-if="result.reasons.length" class="timing-reasons">
          <li v-for="(reason, index) in result.reasons" :key="index">{{ reason }}</li>
        </ul>
        <p v-else class="timing-message">{{ formatExplanation(result.explanation) }}</p>

        <section v-if="result.recommended_windows.length || result.window_unavailable_reason" class="timing-block" aria-label="推荐联系时间">
          <h3 class="timing-section-label">推荐联系时间 <span>客户当地时间</span></h3>
          <ul v-if="result.recommended_windows.length" class="timing-windows">
            <li v-for="(item, index) in result.recommended_windows" :key="index">
              {{ formatTime(item.customer_local_start || item.start_at) }} – {{ formatTime(item.customer_local_end || item.end_at) }}
            </li>
          </ul>
          <p v-else class="timing-message">{{ result.window_unavailable_reason }}</p>
        </section>

        <details class="timing-block timing-disclosure">
          <summary>查看解释和建议文案</summary>
          <p class="timing-message">{{ adviceLoading ? '正在获取解释…' : explanationSource }}</p>
          <p>{{ displayedExplanation }}</p>
          <p v-if="advice?.opening_message">{{ advice.opening_message }}</p>
          <p v-if="adviceError" role="status">{{ adviceError }} <button class="timing-link" :disabled="adviceLoading" @click="retryAdvice">重试</button></p>
          <button type="button" class="timing-link" @click="copyAdvice(advice?.opening_message || displayedExplanation)">
            {{ advice?.opening_message ? '复制开场白' : '复制说明' }}
          </button>
          <span v-if="adviceCopyMessage" class="timing-message" role="status">{{ adviceCopyMessage }}</span>
        </details>

        <section class="timing-block" aria-label="相关经验">
          <h3 class="timing-section-label">相关经验</h3>
          <p v-if="experienceLoading" class="timing-message" role="status">正在查找相关经验…</p>
          <p v-if="experienceError" class="timing-message" role="status">
            {{ experienceError }} <button class="timing-link" :disabled="experienceLoading" @click="retryExperience">重试</button>
          </p>
          <p v-if="experienceNotice" class="timing-message" role="status">{{ experienceNotice }}</p>
          <p v-if="experienceItems.length && experienceFallback" class="timing-message">以下为地区参考。</p>
          <ul v-if="experienceItems.length" class="timing-experience">
            <li v-for="item in experienceItems" :key="item.entry_id || item.title">
              <a v-if="experienceLink(item)" :href="experienceLink(item)" class="timing-reference timing-link" target="_blank" rel="noopener noreferrer">
                <span>{{ item.title }}</span><span class="timing-experience-source">{{ item.source_name }} ↗</span>
              </a>
              <details v-else>
                <summary class="timing-reference timing-link">
                  <span>{{ item.title }}</span><span class="timing-experience-source">{{ item.is_demo ? '本地演示' : item.source_name }}</span>
                </summary>
                <p>{{ item.snippet }}</p>
              </details>
            </li>
          </ul>
          <p v-else-if="!experienceError && !experienceLoading" class="timing-message">暂未找到相关经验。</p>
        </section>

        <div class="timing-footer">
          <RouterLink class="timing-link" :to="{path:'/workspace', query:{customer_id:result.customer_id, check_id:result.check_id}}">
            查看历史 →
          </RouterLink>
          <RouterLink class="timing-link" :to="{path:'/workspace', query:{customer_id:result.customer_id, check_id:result.check_id, feedback:'1'}}">
            提交反馈 →
          </RouterLink>
          <RouterLink class="timing-link" :to="{name:'deal-reviews'}">查找成交经验 →</RouterLink>
          <RouterLink v-if="selectedCustomer?.country_code" class="timing-link"
            :to="{ name: 'market', query: { country: selectedCustomer.country_code } }">查看所在市场 →</RouterLink>
        </div>
      </section>
      <div v-else class="timing-empty" role="status">
        <h2 class="timing-section-label">判断结果</h2>
        <p>{{ timeCheckStore.loading ? '正在判断联系时机…' : '完成判断后，这里会显示联系建议。' }}</p>
      </div>
    </aside>
  </div>
</template>

<style scoped>
.timing-page {
  --timing-label: #4d5969;
  --timing-value: #18202b;
  display: grid;
  grid-template-columns: minmax(0, .9fr) minmax(0, 1.1fr);
  align-items: start;
  gap: clamp(26px, 5vw, 64px);
  font-size: var(--type-body);
  line-height: 1.65;
  color: var(--timing-value);
}
.timing-input, .timing-output { min-width: 0; }
.timing-output { min-height: 135px; padding: 6px 0 0 clamp(18px, 3vw, 38px); border-left: 1px solid var(--line); overflow-wrap: anywhere; }
.timing-empty h2 { margin: 0; line-height: 1.35; }
.timing-empty p { margin: 8px 0 0; color: var(--muted); }
.timing-header { margin-bottom: 31px; }
.timing-header h1 {
  letter-spacing: -.045em;
  line-height: 1.18;
}
.timing-form { padding: clamp(18px, 4vw, 30px); border: 1px solid var(--line); border-radius: 16px; background: var(--paper-light); }
.timing-fields { display: grid; gap: 18px; }
.timing-form label { display: block; margin-bottom: 7px; font-weight: 700; }
.timing-section-label {
  color: var(--timing-label);
  font-size: var(--type-body);
  font-weight: 650;
}
.timing-form .timing-section-label { font-weight: 500; }
.send-time-group { min-width: 0; }
.send-time-heading { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 4px 8px; margin-bottom: 8px; }
.send-time-heading h2 { margin: 0; }
.local-time h2 { margin: 0 0 8px; }
.timing-section-label span { margin-left: 5px; color: var(--timing-label); font-size: var(--type-meta); font-weight: 400; overflow-wrap: anywhere; }
.time-values { display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr); gap: 9px; }
.time-values > div { min-width: 0; }
.time-values label {
  display: block;
  margin-bottom: 4px;
  color: var(--timing-label);
  font-size: var(--type-meta);
  font-weight: 400;
}
.time-values .field-control { font-variant-numeric: tabular-nums; }
.preset-menu { position: relative; margin-left: auto; }
.preset-menu summary {
  display: flex; align-items: center; gap: 7px; padding: 4px 7px; border-radius: 6px;
  color: var(--timing-label);
  font-size: var(--type-meta);
  cursor: pointer;
  list-style: none;
}
.preset-menu summary::-webkit-details-marker { display: none; }
.preset-menu summary:hover, .preset-menu[open] summary { background: var(--paper-muted); }
.preset-chevron { width: 6px; height: 6px; margin-top: -3px; border-right: 1.5px solid; border-bottom: 1.5px solid; transform: rotate(45deg); }
.preset-menu[open] .preset-chevron { margin-top: 3px; transform: rotate(225deg); }
.preset-panel {
  position: absolute;
  z-index: 1;
  right: 0;
  top: calc(100% + 5px);
  width: min(270px, 75vw);
  padding: 4px;
  background: var(--paper-light);
  border: 1px solid var(--line);
  border-radius: 9px;
  box-shadow: 0 8px 24px rgb(23 40 58 / 12%);
}
.preset-hint {
  margin: 2px 8px 4px;
  color: var(--timing-label);
  font-size: var(--type-meta);
}
.preset-panel button {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 0 8px;
  width: 100%;
  min-height: 39px;
  padding: 6px 8px;
  border: 0;
  border-radius: 5px;
  background: transparent;
  color: var(--timing-value);
  font-size: var(--type-meta);
  text-align: left;
  cursor: pointer;
}
.preset-panel button:hover { background: var(--paper-muted); }
.preset-panel button span { color: var(--timing-label); }
.preset-panel button strong { font-weight: 650; font-variant-numeric: tabular-nums; }
.timing-form :is(input, select).field-control {
  min-width: 0;
  width: 100%;
  min-height: 48px;
  border: 1.5px solid #afc2dc;
  background: var(--paper-light);
  color: var(--timing-value);
  font-size: var(--type-body);
  font-weight: 650;
}
.timing-form input.field-control[readonly] {
  background: var(--paper);
}
.timing-form input[readonly]::-webkit-calendar-picker-indicator {
  visibility: hidden;
}
.timing-actions, .timing-result-top { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 16px; }
.timing-actions { margin-top: 22px; }
.timing-submit { min-height: 46px; padding: 10px 17px; margin-left: auto; }
.timing-message, .timing-quality, .timing-experience-source {
  color: var(--timing-label);
  font-size: var(--type-meta);
}
.timing-kicker { margin: 0 0 6px; }
.timing-message { margin: 7px 0; }
.timing-result h2 { margin: 0; font-size: var(--type-title); font-weight: 750; line-height: 1.35; }
.timing-result h2 .rule-status-label { font-size: inherit; }
[data-status="YELLOW"] .timing-result-top {
  padding: 12px 16px;
  border: 1px solid #efd47b;
  border-radius: 9px;
  background: #fff4c8;
}
.timing-reasons, .timing-windows { padding-inline-start: 22px; }
.timing-block { margin-top: 23px; padding-top: 17px; border-top: 1px solid var(--line); }
.timing-block h3, .timing-disclosure > summary { margin: 0; }
.timing-disclosure > summary { font-weight: 650; }
.timing-link { padding: 0; border: 0; background: transparent; color: var(--accent-dark); font: inherit; text-decoration: underline; text-underline-offset: 4px; cursor: pointer; overflow-wrap: anywhere; }
.timing-link:hover { color: var(--ink); }
.timing-disclosure > summary { cursor: pointer; }
.timing-experience { padding: 0; margin: 12px 0; list-style: none; }
.timing-experience li + li { border-top: 1px solid var(--line); }
.timing-reference { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; padding: 11px 0; text-decoration: none; }
.timing-reference > span:first-child { text-decoration: underline; text-underline-offset: 4px; }
.timing-reference:focus-visible { border-radius: 4px; }
.timing-experience li p { margin: 0 0 10px; }
.timing-experience-source { flex-shrink: 0; }
.timing-footer { display: flex; flex-wrap: wrap; gap: 8px 20px; margin-top: 13px; }
@media (max-width: 860px) {
  .timing-page { grid-template-columns: minmax(0, 1fr); max-width: 760px; margin: 0 auto; }
  .timing-output { min-height: 0; padding: 22px 0 0; border-left: 0; border-top: 1px solid var(--line); }
}
@media (max-width: 560px) {
  .timing-submit { width: 100%; }
  .timing-header { margin-bottom: 22px; }
}
@media (max-width: 360px) {
  .time-values { grid-template-columns: minmax(0, 1fr); }
}
</style>
