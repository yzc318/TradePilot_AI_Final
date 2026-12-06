import { http } from './http'
import type { ApiResponse, ContactCheckData } from '../types/time'
import type { AdviceGenerateData } from './day5'
export interface MemoryNote { note_id: string; note_text: string; note_scope: string; note_outcome: string; source_type: string; verified: boolean; note_updated_at: string }
export interface Memory { customer_id: string; customer_notes: MemoryNote[]; missing_data: string[]; data_quality: string }
export interface HistoryPage { items: ContactCheckData[]; total: number; page: number; page_size: number }
export interface SavedExplanation { explanation_id: string; generated_at: string; output: AdviceGenerateData }
export function unwrap<T>(response: { data: ApiResponse<T> }): T {
 if (!response.data.success || response.data.data === null) throw new Error(response.data.error?.message || '请求未完成')
 return response.data.data
}
export async function getMemory(customer_id: string) { return unwrap(await http.get<ApiResponse<Memory>>('/customer/memory', { params: { customer_id } })) }
export async function saveMemory(customer_id: string, body: Omit<MemoryNote,'note_id'|'note_updated_at'>) { return unwrap(await http.post<ApiResponse<MemoryNote>>('/customer/memory', body, { params: { customer_id } })) }
export async function getHistory(customer_id: string, page = 1) { return unwrap(await http.get<ApiResponse<HistoryPage>>('/customer/history', { params: { customer_id, page, page_size: 10 } })) }
export async function getExplanations(customer_id: string, check_id: string) { return unwrap(await http.get<ApiResponse<SavedExplanation[]>>('/customer/explanations', { params: { customer_id, check_id } })) }
export async function sendFeedback(body: { customer_id: string; check_id: string; feedback_type: string; rating: string; comment: string }) { return unwrap(await http.post<ApiResponse<{feedback_id:string}>>('/experience/feedback', body)) }

export async function updateMemory(customer_id:string, note_id:string, body:Omit<MemoryNote,'note_id'|'note_updated_at'>) { return unwrap(await http.put<ApiResponse<MemoryNote>>(`/customer/memory/${note_id}`,body,{params:{customer_id}})) }
