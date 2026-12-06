import { http } from './http'
import { unwrap } from './day6'
import type { ExperienceSearchData } from './day5'
import type { ApiResponse, ContactCheckData } from '../types/time'

export type MarketCountry = 'DE' | 'US' | 'JP'
export interface Overview {
  country: MarketCountry
  name: string
  reference_timezone: string
  reference_date: string
  coverage_years: number[]
  calendar_scope: string
  communication_tip: string
  risk: string
  checked_on: string
}
export interface HolidayCalendar {
  country: MarketCountry
  year: number
  source_name: string
  source_url: string
  calendar_scope: string
  checked_on: string
  items: Array<{
    date: string
    name: string
    kind: 'holiday' | 'observed' | 'bank_closure' | 'public_day'
    nominal_date: string | null
  }>
}
export interface MarketInsights {
  country: MarketCountry
  references: ExperienceSearchData & { cache: { hit: boolean } }
  timing: ContactCheckData | null
  guidance: {
    next_step: string
    interpretation: string
    communication_advice: string[]
    risks: string[]
    prompt_version: string
    choice: string
    generation_source: 'AI' | 'TEMPLATE'
    fallback_code: string | null
    generated_at: string
  }
}
export async function getMarketOverview(country: MarketCountry) {
  return unwrap(await http.get<ApiResponse<Overview>>('/market/overview', { params: { country } }))
}
export async function getMarketCalendar(country: MarketCountry, year: number) {
  return unwrap(await http.get<ApiResponse<HolidayCalendar>>('/market/holidays', { params: { country, year } }))
}
export async function getMarketInsights(country: MarketCountry, useAi: boolean, contact: {customer_id: string; beijing_datetime: string} | null = null, useZhihu = true) {
  return unwrap(await http.post<ApiResponse<MarketInsights>>('/market/insights', { country, use_ai: useAi, contact, use_zhihu: useZhihu }, { timeout: 22000 }))
}
