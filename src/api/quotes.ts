import { http } from './http'
import { unwrap } from './day6'
import type { ApiResponse, ContactCheckData } from '../types/time'

export const tradeTerms = ['EXW', 'FCA', 'FOB', 'CFR', 'CIF', 'CPT', 'CIP', 'DAP', 'DPU', 'DDP', 'FAS'] as const
export type TradeTerm = typeof tradeTerms[number]
export type QuoteBasis = 'HISTORY' | 'DEMO_COST' | 'INSUFFICIENT'
export interface QuoteRequest {
  submission_id?: string
  product: string
  market: string
  specification: string
  unit: string
  currency: string
  trade_term: TradeTerm
  quantity: number
  target_price: string | null
  delivery_date: string | null
  notes: string
  is_demo: boolean
  use_ai: boolean
  contact: { customer_id: string; beijing_datetime: string } | null
}
export interface QuoteSummary {
  quote_id: string
  created_at: string
  product: string
  market: string
  basis: QuoteBasis
  is_demo: boolean
}
interface QuotePage {
  items: QuoteSummary[]
  total: number
  page: number
  page_size: number
}
export interface QuoteResult {
  quote_id: string
  created_at: string
  requirement: QuoteRequest
  basis: QuoteBasis
  confidence: 'LIMITED' | 'DEMO' | 'INSUFFICIENT'
  price: {
    unit_low: string
    unit_high: string
    unit_recommended: string
    total_recommended: string
    target_position: 'BELOW' | 'IN_RANGE' | 'ABOVE' | null
  } | null
  cost: {
    source_id: string
    updated_on: string
    components: Array<{ label: string; unit_cost: string }>
    total_unit_cost: string
    markup_low: string
    markup_high: string
  } | null
  comparable_orders: Array<{ id: string; closed_on: string; quantity: number; unit_price: string; is_demo: boolean }>
  knowledge_refs: Array<{ citation_id: string; title: string; snippet: string; source_name: string; updated_at: string; source_url: string | null }>
  knowledge_status: 'MATCHED' | 'NO_MATCH' | 'UNAVAILABLE'
  advice: {
    explanation: string
    negotiation: string
    risks: string[]
    generation_source: 'AI' | 'TEMPLATE'
    fallback_code: string | null
  }
  timing: ContactCheckData | null
}

export async function generateQuote(body: QuoteRequest) {
  return unwrap(await http.post<ApiResponse<QuoteResult>>('/quote/generate', body))
}
export async function getQuoteHistory(page: number) {
  return unwrap(await http.get<ApiResponse<QuotePage>>('/quote/history', { params: { page } }))
}
export async function getQuote(id: string) {
  return unwrap(await http.get<ApiResponse<QuoteResult>>('/quote/history/' + encodeURIComponent(id)))
}
