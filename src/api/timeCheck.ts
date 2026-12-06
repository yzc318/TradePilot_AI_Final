import type { ApiResponse, ContactCheckData, ContactCheckRequest } from '../types/time'
import { http } from './http'

export async function checkContactTiming(payload: ContactCheckRequest): Promise<ContactCheckData> {
  const response = await http.post<ApiResponse<ContactCheckData>>('/customer/time-check', payload)
  if (!response.data.success || !response.data.data) {
    throw new Error(response.data.error?.message || '联系时机判断失败')
  }
  return response.data.data
}
