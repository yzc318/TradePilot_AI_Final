import axios from 'axios'
import { http } from './http'
import type { ApiResponse, TimeConvertData, TimeConvertRequest } from '../types/time'

export async function convertTime(payload: TimeConvertRequest): Promise<TimeConvertData> {
  const response = await http.post<ApiResponse<TimeConvertData>>('/time/convert', payload)
  const body = response.data

  if (!body.success || !body.data) {
    throw new Error(body.error?.message || '时间转换接口没有返回有效数据。')
  }

  return body.data
}

export function getTimeConvertError(error: unknown): {
  code: string
  message: string
  details: Record<string, unknown>
} {
  if (axios.isAxiosError(error)) {
    const responseBody = error.response?.data as ApiResponse<never> | undefined
    if (responseBody?.error) {
      return {
        code: responseBody.error.code,
        message: responseBody.error.message,
        details: (responseBody.error.details || {}) as Record<string, unknown>,
      }
    }

    if (error.code === 'ECONNABORTED') {
      return {
        code: 'REQUEST_TIMEOUT',
        message: '时间转换请求超时，请检查后端服务后重试。',
        details: {},
      }
    }

    if (!error.response) {
      return {
        code: 'BACKEND_UNREACHABLE',
        message: '无法连接 time-convert 后端。请确认 Python 服务已在 http://localhost:8000 启动。',
        details: {},
      }
    }
  }

  return {
    code: 'TIME_CONVERT_FAILED',
    message: error instanceof Error ? error.message : '时间转换失败，请检查输入后重试。',
    details: {},
  }
}
