import { http } from './http'
import type { ApiResponse, ContactCheckData } from '../types/time'
import type { Customer } from '../types/customer'

export interface AdviceGenerateData {
  check_id: string
  status: ContactCheckData['status']
  explanation: string
  opening_message: string | null
  structured_explanation?: {
    verdict: string
    why?: string[]
    data_limits?: string[]
    next_step?: string
  }
  fact_refs?: string[]
  blocked_actions?: string[]
  snapshot?: { rule_version: string | null; evaluated_at: string | null; data_quality: string | null; is_demo: boolean }
  read_only?: true
  generation_source: 'AI' | 'TEMPLATE' | 'NONE'
  degradation: { is_degraded: boolean; services_unavailable: string[]; reason?: string | null }
}

export interface ExperienceItem {
  entry_id?: string
  title: string
  snippet: string
  scope?: 'COUNTRY' | 'GLOBAL'
  relevance?: number
  matched_terms?: string[]
  source_name: string
  source_type: 'ZHIHU_REFERENCE' | 'DEMO_REFERENCE'
  is_demo?: boolean
  source_url: string | null
  published_at: string | null
  retrieved_at: string
  reliability: 'UNVERIFIED'
}

export interface ExperienceSearchData {
  items: ExperienceItem[]
  total_candidates?: number
  returned?: number
  query_status?: 'MATCHED' | 'FALLBACK' | 'NO_MATCH'
  index?: { index_version: string; strategy: string; is_demo_index: boolean; entry_count: number }
  degradation: { is_degraded: boolean; services_unavailable: string[]; reason?: string }
}

export async function generateAdvice(ruleResult: ContactCheckData): Promise<AdviceGenerateData> {
  const response = await http.post<ApiResponse<AdviceGenerateData>>('/advice/generate', {
    customer_id: ruleResult.customer_id,
    check_id: ruleResult.check_id,
    language: 'zh-CN',
  })
  const data = response.data.data
  if (!response.data.success || !data) {
    throw new Error(response.data.error?.message || 'AI 文案生成暂不可用。')
  }
  if (data.check_id !== ruleResult.check_id || data.status !== ruleResult.status) {
    throw new Error('建议接口返回的规则快照与当前判断不一致，已隐藏该建议。')
  }
  return data
}

export async function searchExperience(ruleResult: ContactCheckData, customer?: Customer): Promise<ExperienceSearchData> {
  const query = [customer?.country, customer?.city, ...ruleResult.reason_codes, ...ruleResult.reasons]
    .filter(Boolean)
    .join(' ')
    .slice(0, 200)
  const response = await http.post<ApiResponse<ExperienceSearchData>>('/experience/search', {
    customer_id: ruleResult.customer_id,
    query: query || ruleResult.status,
    ...(customer?.country_code ? { country_code: customer.country_code } : {}),
    ...(customer?.region_code ? { region_code: customer.region_code } : {}),
    ...(customer?.city_code ? { city_code: customer.city_code } : {}),
    limit: 5,
  })
  if (!response.data.success || !response.data.data) {
    throw new Error(response.data.error?.message || '经验检索暂不可用。')
  }
  return response.data.data
}
