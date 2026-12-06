import { http } from './http'
import type { CustomerDraft } from '../types/customer'
import { unwrap } from './day6'
import type { Customer } from '../types/customer'
import { mockCustomers } from '../data/mockCustomers'
import type { ApiResponse } from '../types/time'

const MOCK_DELAY_MS = 350

/**
 * 开发/演示默认读取本地模拟数据。
 * 将 VITE_USE_MOCK_API=false 后，读取业务后端分页列表并映射为前端客户模型。
 */
export async function getCustomerList(): Promise<Customer[]> {
  const useMockApi = import.meta.env.VITE_USE_MOCK_API === 'true'

  if (useMockApi) {
    await new Promise((resolve) => window.setTimeout(resolve, MOCK_DELAY_MS))
    return mockCustomers.map((customer) => ({ ...customer }))
  }

  const response = await http.get<ApiResponse<{
    items: Array<{
      customer_id: string
      name: string
      company: string
      country: string
      country_code: 'DE' | 'US' | 'JP'
      city?: string | null
      region_code?: string | null
      city_code?: string | null
      customer_timezone: string
      customer_notes?: string
      email?: string | null
      phone?: string | null
      last_contact_at?: string | null
      is_demo?: boolean
    }>
    page: number
    page_size: number
    total: number
  }>>('/customer/list', { params: { page: 1, page_size: 100 } })
  if (!response.data.success || !response.data.data) {
    throw new Error(response.data.error?.message || '客户列表加载失败。')
  }
  return response.data.data.items.map((customer) => ({
    id: customer.customer_id,
    name: customer.name,
    company: customer.company,
    country: customer.country,
    country_code: customer.country_code,
    region_code: customer.region_code || undefined,
    city_code: customer.city_code || undefined,
    city: customer.city || '',
    region: customer.region_code || '',
    timezone: customer.customer_timezone,
    notes: customer.customer_notes || '',
    email: customer.email || '',
    phone: customer.phone || '',
    lastContactAt: customer.last_contact_at || '',
    isDemo: customer.is_demo,
  }))
}


function customerPayload(draft: CustomerDraft) {
  const codes: Record<string,string> = {'美国':'US','德国':'DE','日本':'JP','US':'US','DE':'DE','JP':'JP','United States':'US','Germany':'DE','Japan':'JP'}
  const country_code = codes[draft.country.trim().split(' · ')[0]]
  if (!country_code) throw new Error('当前后端支持美国、德国、日本，请填写其中一个国家。')
  return {name:draft.name,company:draft.company,country:draft.country,country_code,region_code:draft.region?.trim() || null,city_code:draft.city_code || null,city:draft.city,customer_timezone:draft.timezone,customer_notes:draft.notes || '',email:draft.email?.trim() || null,phone:draft.phone?.trim() || null,last_contact_at:draft.lastContactAt ? (draft.lastContactAt.length===16 ? draft.lastContactAt+':00+08:00' : draft.lastContactAt) : null}
}
type SavedCustomer = {customer_id:string;country_code:Customer['country_code'];last_contact_at:string|null;is_demo:boolean;region_code:string|null;city_code:string|null}
export async function createCustomer(draft: CustomerDraft, id?: string): Promise<Customer> {
  const payload = customerPayload(draft)
  const data = unwrap(await (id ? http.patch<ApiResponse<SavedCustomer>>('/customer/'+encodeURIComponent(id), payload) : http.post<ApiResponse<SavedCustomer>>('/customer',payload)))
  return {...draft,id:data.customer_id,country_code:data.country_code,region_code:data.region_code || undefined,city_code:data.city_code || undefined,isDemo:data.is_demo,lastContactAt:data.last_contact_at || ''}
}
