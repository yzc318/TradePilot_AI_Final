<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { useCustomerStore } from '../stores/customer'
import type { CustomerDraft } from '../types/customer'
import { isValidTimezone } from '../utils/time'
import { suggestTimezoneByLocation } from '../utils/timezone'

const customerStore = useCustomerStore()
const searchQuery = ref('')
const countryFilter = ref('全部国家')
const selectedCustomerId = ref(customerStore.activeCustomerId)
const showCreateForm = ref(false)
const editingId = ref('')
const formError = ref('')
const saving = ref(false)
const timezoneAutoFilled = ref(false)

const draft = reactive<CustomerDraft>({
  name: '',
  company: '',
  country: '',
  city: '',
  region: '',
  timezone: '',
  email: '',
  phone: '',
  notes: '',
  contactPreference: '',
  lastContactAt: '',
})

const timezoneSuggestion = computed(() =>
  suggestTimezoneByLocation(draft.country, draft.city, draft.region),
)

watch(
  [() => draft.country, () => draft.city, () => draft.region],
  () => {
    // Only update the field while it is empty or still contains our own suggestion.
    // A user-entered timezone is never silently overwritten.
    if (!draft.timezone.trim() || timezoneAutoFilled.value) {
      draft.timezone = timezoneSuggestion.value ?? ''
      timezoneAutoFilled.value = Boolean(timezoneSuggestion.value)
    }
  },
)

const countries = computed(() => [...new Set(customerStore.customers.map((customer) => customer.country))].sort())
const filteredCustomers = computed(() => {
  const keyword = searchQuery.value.trim().toLowerCase()
  return customerStore.customers.filter((customer) => {
    const matchesCountry = countryFilter.value === '全部国家' || customer.country === countryFilter.value
    const searchable = [customer.name, customer.company, customer.city, customer.email ?? ''].join(' ').toLowerCase()
    return matchesCountry && (!keyword || searchable.includes(keyword))
  })
})
const selectedCustomer = computed(() =>
  customerStore.customers.find((customer) => customer.id === selectedCustomerId.value),
)

function beijingInput(value?: string) {
  if (!value) return ''
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '' : new Date(date.getTime()+8*3600000).toISOString().slice(0,16)
}
function openEditForm() {
  if (!selectedCustomer.value) return
  resetDraft()
  editingId.value = selectedCustomer.value.id
  Object.assign(draft, selectedCustomer.value, {lastContactAt: beijingInput(selectedCustomer.value.lastContactAt)})
  timezoneAutoFilled.value = false
  showCreateForm.value = true
}
function openCreateForm() {
  resetDraft()
  showCreateForm.value = true
}

function resetDraft() {
  Object.assign(draft, {
    name: '', company: '', country: '', city: '', region: '', timezone: '',
    email: '', phone: '', notes: '', contactPreference: '', lastContactAt: '', country_code: undefined, city_code: undefined, region_code: undefined,
  })
  editingId.value = ''
  formError.value = ''
  timezoneAutoFilled.value = false
}

function applyTimezoneSuggestion() {
  if (!timezoneSuggestion.value) return
  draft.timezone = timezoneSuggestion.value
  timezoneAutoFilled.value = true
}

function markTimezoneManuallyEdited() {
  timezoneAutoFilled.value = false
}

function selectCustomer(id: string) {
  selectedCustomerId.value = id
  customerStore.setActiveCustomer(id)
}

async function submitCustomer() {
  if(saving.value) return
  formError.value = ''
  if (!draft.name.trim() || !draft.company.trim() || !draft.country.trim() || !draft.city.trim()) {
    formError.value = '请填写客户姓名、公司、国家和城市。'
    return
  }
  if (!isValidTimezone(draft.timezone)) {
    formError.value = '请输入有效的 IANA 时区，例如 America/Los_Angeles 或 Europe/Berlin。'
    return
  }

  saving.value = true
  try {
  const customer = await customerStore.addCustomer({
    ...draft,
    name: draft.name.trim(),
    company: draft.company.trim(),
    country: draft.country.trim(),
    city: draft.city.trim(),
    email: draft.email?.trim(),
    phone: draft.phone?.trim(),
    notes: draft.notes?.trim(),
    contactPreference: draft.contactPreference?.trim(),
    lastContactAt: editingId.value && selectedCustomer.value && beijingInput(selectedCustomer.value.lastContactAt) === draft.lastContactAt ? selectedCustomer.value.lastContactAt : draft.lastContactAt,
    city_code: editingId.value && selectedCustomer.value && (draft.country !== selectedCustomer.value.country || draft.city !== selectedCustomer.value.city || draft.region !== selectedCustomer.value.region) ? undefined : draft.city_code,
  }, editingId.value || undefined)
  selectedCustomerId.value = customer.id
  customerStore.setActiveCustomer(customer.id)
  showCreateForm.value = false
  resetDraft()
  } catch(error) { formError.value = error instanceof Error ? error.message : "客户保存失败" } finally { saving.value = false }
}

async function loadCustomers() {
  await customerStore.loadCustomers(true)
  if (!customerStore.customers.some((customer) => customer.id === selectedCustomerId.value)) {
    selectedCustomerId.value = customerStore.customers[0]?.id ?? ''
  }
  if (selectedCustomerId.value) customerStore.setActiveCustomer(selectedCustomerId.value)
}

onMounted(async () => {
  await customerStore.loadCustomers()
  if (!customerStore.customers.some((customer) => customer.id === selectedCustomerId.value)) {
    selectedCustomerId.value = customerStore.customers[0]?.id ?? ''
  }
  if (selectedCustomerId.value) customerStore.setActiveCustomer(selectedCustomerId.value)
})
</script>

<template>
  <div class="view-stack customer-page">
    <div class="intro-row">
      <h1>客户管理</h1>
      <button class="button button-primary" @click="openCreateForm">＋ 新增客户</button>
    </div>

    <div class="metric-grid">
      <div class="metric-card"><span>客户总数</span><strong>{{ customerStore.customerCount }}</strong><small>当前已保存客户</small></div>
      <div class="metric-card"><span>覆盖国家 / 地区</span><strong>{{ countries.length }}</strong><small>按客户国家统计</small></div>
      <div class="metric-card"><span>当前筛选结果</span><strong>{{ filteredCustomers.length }}</strong><small>随搜索条件变化</small></div>
    </div>

    <div v-if="customerStore.loading" class="state-box page-state"><span class="loading-spinner"></span><div><strong>正在加载客户</strong><p>请稍候。</p></div></div>
    <div v-else-if="customerStore.error" class="state-box state-error page-state">
      <span class="state-symbol">!</span><div class="state-content"><strong>客户数据加载失败</strong><p>{{ customerStore.error }}</p><button class="button button-secondary button-small" @click="loadCustomers">重新加载</button></div>
    </div>

    <div v-else class="customer-workspace">
      <section class="panel customer-list-panel">
        <div class="list-toolbar">
          <div><h2>客户列表</h2><p>选择客户查看详细资料</p></div>
          <div class="filter-row">
            <input v-model="searchQuery" class="field-control search-control" type="search" placeholder="搜索姓名、公司、城市" aria-label="搜索客户" />
            <select v-model="countryFilter" class="field-control country-filter" aria-label="按国家筛选">
              <option>全部国家</option>
              <option v-for="country in countries" :key="country" :value="country">{{ country }}</option>
            </select>
          </div>
        </div>

        <div v-if="filteredCustomers.length" class="customer-list">
          <button
            v-for="customer in filteredCustomers"
            :key="customer.id"
            class="customer-list-item"
            :class="{ selected: selectedCustomerId === customer.id }"
            @click="selectCustomer(customer.id)"
          >
            <span class="customer-avatar">{{ customer.name.slice(0, 1) }}</span>
            <span class="customer-list-main"><strong>{{ customer.name }}</strong><small>{{ customer.company }}</small></span>
            <span class="customer-list-location"><strong>{{ customer.city }}</strong><small>{{ customer.country }}</small></span>
            <span class="list-chevron">›</span>
          </button>
        </div>
        <div v-else class="empty-state"><div class="empty-state-icon">⌕</div><strong>没有找到匹配的客户</strong><p>调整搜索词或国家筛选条件试试。</p><button class="button button-secondary button-small" @click="searchQuery = ''; countryFilter = '全部国家'">清除筛选</button></div>
      </section>

      <section class="panel customer-detail-panel">
        <template v-if="selectedCustomer">
          <div class="detail-topline"><span class="detail-eyebrow">{{ selectedCustomer.isDemo ? '演示客户' : '客户档案' }}</span><button type="button" class="button button-secondary button-small" @click="openEditForm">编辑客户</button></div>
          <div class="detail-identity">
            <div class="detail-avatar">{{ selectedCustomer.name.slice(0, 1) }}</div>
            <div><h2>{{ selectedCustomer.name }}</h2><p>{{ selectedCustomer.company }}</p></div>
          </div>
          <div class="detail-section">
            <h3>基础资料</h3>
            <div class="detail-grid">
              <div><span>国家 / 地区</span><strong>{{ selectedCustomer.country }}</strong></div>
              <div><span>城市</span><strong>{{ selectedCustomer.city }}</strong></div>
              <div><span>州 / 省</span><strong>{{ selectedCustomer.region || '未填写' }}</strong></div>
              <div><span>客户 ID</span><strong class="mono-value">{{ selectedCustomer.id }}</strong></div>
              <div><span>邮箱</span><strong>{{ selectedCustomer.email || '未填写' }}</strong></div>
              <div><span>电话</span><strong>{{ selectedCustomer.phone || '未填写' }}</strong></div>
            </div>
          </div>
          <div class="detail-section timezone-detail">
            <h3>所在地时区</h3>
            <strong>{{ selectedCustomer.timezone }}</strong>
          </div>
          <div class="detail-section">
            <h3>沟通背景</h3>
            <div class="detail-note"><span>联系偏好</span><RouterLink :to="{path:'/workspace',query:{customer_id:selectedCustomer.id}}">查看或修改已保存偏好</RouterLink></div>
            <div class="detail-note"><span>客户备注</span><p>{{ selectedCustomer.notes || '暂无备注' }}</p></div>
            <div class="detail-note"><span>最近联系</span><p>{{ selectedCustomer.lastContactAt ? beijingInput(selectedCustomer.lastContactAt).replace('T', ' ') + '（北京时间）' : '暂无记录' }}</p></div>
          </div>
          <div class="detail-actions"><RouterLink :to="{ name: 'contact-timing' }" class="button button-primary button-full">为该客户安排联系时间 <span>→</span></RouterLink></div>
        </template>
        <div v-else class="empty-state detail-empty"><div class="empty-state-icon">♙</div><strong>选择一位客户</strong><p>客户详细资料将在这里展示。</p></div>
      </section>
    </div>


    <div v-if="showCreateForm" class="modal-backdrop" @keydown.esc="!saving && (showCreateForm = false)">
      <section class="modal-card" role="dialog" aria-modal="true" aria-labelledby="create-customer-title">
        <div class="modal-heading"><div><span class="detail-eyebrow">{{ editingId ? "EDIT CUSTOMER" : "NEW CUSTOMER" }}</span><h2 id="create-customer-title">{{ editingId ? "编辑客户" : "新增客户" }}</h2></div><button class="icon-button" aria-label="关闭"  :disabled="saving" @click="showCreateForm = false">×</button></div>
        <form class="customer-form" @submit.prevent="submitCustomer">
          <div class="form-grid">
            <label>客户姓名 *<input v-model="draft.name" class="field-control" required placeholder="例如 Alex Morgan" /></label>
            <label>公司名称 *<input v-model="draft.company" class="field-control" required placeholder="公司名称" /></label>
            <label>国家 *<input v-model="draft.country" class="field-control" required placeholder="例如 美国" /></label>
            <label>城市 *<input v-model="draft.city" class="field-control" required placeholder="例如 洛杉矶" /></label>
            <label>地区代码<input v-model="draft.region" class="field-control" placeholder="例如 US-CA（选填）" /></label>
            <label>IANA 时区 *<input v-model="draft.timezone" class="field-control" required placeholder="填写或根据所在地自动推荐" @input="markTimezoneManuallyEdited" /></label>
            
            
          </div>
          <p v-if="timezoneSuggestion" class="field-hint timezone-suggestion">
            根据所在地推荐：<strong>{{ timezoneSuggestion }}</strong>。
            <span v-if="timezoneAutoFilled">已自动填入，请核对。</span>
            <span v-else>当前填写值与推荐值可能不同，请核对。</span>
            <button type="button" class="timezone-suggestion-button" @click="applyTimezoneSuggestion">使用推荐时区</button>
          </p>
          
          <div class="form-grid">
            <label>邮箱<input v-model="draft.email" type="email" maxlength="254" class="field-control" /></label>
            <label>电话<input v-model="draft.phone" maxlength="64" class="field-control" /></label>
            <label>最近联系（北京时间）<input v-model="draft.lastContactAt" type="datetime-local" class="field-control" /></label>
          </div>
          <label>客户备注<textarea v-model="draft.notes" class="field-control textarea-control" rows="3" placeholder="记录客户背景、产品需求或跟进事项。" /></label>
          <p v-if="formError" class="form-error" role="alert">{{ formError }}</p>
          <div class="modal-actions"><button type="button" class="button button-secondary" :disabled="saving" @click="showCreateForm = false">取消</button><button type="submit" class="button button-primary" :disabled="saving">{{saving ? "正在保存…" : "保存客户"}}</button></div>
        </form>
      </section>
    </div>
  </div>
</template>

<style scoped>
.metric-card {
  background: var(--paper-light);
  border-color: var(--line);
  box-shadow: none;
}

.metric-card strong,
.list-toolbar h2,
.customer-list-main strong,
.detail-identity h2,
.detail-section h3,
.detail-grid strong,
.modal-heading h2,
.empty-state strong {
  color: var(--ink);
}

.metric-card span,
.metric-card small,
.list-toolbar p,
.customer-list-main small,
.customer-list-location strong,
.customer-list-location small,
.detail-eyebrow,
.detail-identity p,
.detail-grid span,
.detail-note span,
.detail-note p,
.timezone-detail p,
.customer-form label,
.empty-state p,
.demo-disclaimer {
  color: var(--muted);
  font-size: var(--type-meta);
}

.metric-card strong { font-size: var(--type-title); }
.customer-list-main strong, .detail-grid strong, .empty-state strong,
.state-box strong, .detail-identity h2, .modal-heading h2 {
  font-size: var(--type-body);
}
.detail-grid .mono-value { font-family: inherit; font-size: var(--type-meta); }
.customer-avatar, .detail-avatar, .empty-state-icon, .icon-button, .list-chevron { font-size: var(--type-body); }
.local-badge { font-size: var(--type-meta); }

.customer-avatar, .detail-avatar, .empty-state-icon, .icon-button, .local-badge {
  color: var(--accent-dark);
  background: var(--paper-muted);
}

.customer-list-item, .timezone-detail, .detail-identity, .detail-section, .modal-card {
  border-color: var(--line);
}

.customer-list-item { background: var(--paper-light); }
.customer-list-item:hover { background: #f3f7ff; border-color: #cbdcf4; }
.customer-list-item.selected {
  background: #eaf2ff;
  border-color: #afc9ed;
  box-shadow: inset 3px 0 var(--accent);
}
.list-chevron { color: var(--muted); }

.timezone-detail, .timezone-suggestion { background: var(--paper); }
.timezone-detail > strong { color: var(--ink); font-weight: 700; }
.timezone-suggestion { border-color: var(--line); color: var(--muted); font-size: var(--type-meta); }
.timezone-suggestion strong { color: var(--ink); font-size: inherit; }
.timezone-suggestion-button, .detail-note a { color: var(--accent-dark); font-size: var(--type-meta); }
.detail-note a { text-underline-offset: 3px; }

.field-control {
  background: var(--paper-light);
  color: var(--ink);
  border-color: #cbd9ec;
}
.field-control::placeholder { color: #586b80; }
.button-secondary, .button-secondary:hover {
  color: var(--accent-dark);
  background: var(--paper-light);
  border-color: var(--line);
}
.modal-backdrop { background: rgb(23 40 58 / 45%); }
.modal-card { background: var(--paper-light); }
</style>
