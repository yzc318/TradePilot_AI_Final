import { http } from './http'
import { unwrap } from './day6'
import type { ExperienceSearchData } from './day5'
import type { ApiResponse, ContactCheckData } from '../types/time'

export type InquiryField = 'product' | 'quantity' | 'delivery' | 'price' | 'specification' | 'sample'
export type InquiryTopic = 'quote' | 'delivery' | 'sample' | 'specification' | 'general'

export interface InquiryRequest {
  submission_id: string
  customer_id: string
  original_text: string
  beijing_datetime: string
  use_ai: boolean
}

export interface InquirySummary {
  inquiry_id: string
  customer_id: string | null
  customer_name: string
  product: string | null
  created_at: string
}

export interface InquiryDetail extends InquirySummary {
  original_text: string
  timing: ContactCheckData
  analysis: {
    fields: Record<InquiryField, string | null>
    topics: InquiryTopic[]
    pending: InquiryField[]
    reply: string
    summary?: string
    cautions?: string[]
    knowledge_status?: string
    reply_language: 'zh-CN' | 'en-US'
    generation_source: 'AI' | 'TEMPLATE'
    fallback_code: string | null
    knowledge_refs: Array<{
      citation_id: string
      title: string
      snippet: string
      source_name: string
      is_demo: boolean
    }>
  }
}

export interface InquiryPage {
  items: InquirySummary[]
  total: number
  page: number
  page_size: number
}

export async function saveInquiry(body: InquiryRequest) {
  return unwrap(await http.post<ApiResponse<InquiryDetail>>('/inquiries', body))
}

export async function getInquiries(page: number, customerId: string) {
  return unwrap(await http.get<ApiResponse<InquiryPage>>('/inquiries', {
    params: { page, customer_id: customerId || undefined },
  }))
}

export async function getInquiry(id: string) {
  return unwrap(await http.get<ApiResponse<InquiryDetail>>('/inquiries/' + encodeURIComponent(id)))
}

const experienceQueries: Record<InquiryTopic, string> = {
  quote: '外贸询价 报价 沟通经验',
  delivery: '外贸客户 交期 发货 沟通经验',
  sample: '外贸客户 样品 打样 经验',
  specification: '外贸产品 规格确认 沟通经验',
  general: '外贸客户 询盘 回复经验',
}

export async function findInquiryReferences(topic: InquiryTopic) {
  return unwrap(await http.post<ApiResponse<ExperienceSearchData>>('/experience/search', {
    query: experienceQueries[topic],
    limit: 3,
  }))
}
