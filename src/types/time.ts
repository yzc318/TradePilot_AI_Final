/**
 * Day 3 time conversion contract.
 * API JSON fields intentionally stay snake_case to match the backend contract.
 */
export interface TimeConvertRequest {
  /** Wall-clock time only; YYYY-MM-DDTHH:mm:ss, without UTC offset. */
  local_datetime: string
  source_timezone: string
  customer_timezone: string
  /** Required only when a DST fall-back creates two valid instants. */
  selected_utc_offset?: string | null
}

export interface DstTimeOption {
  utc_offset: string
  scheduled_at: string
  utc_datetime: string
}

export interface TimeConvertData {
  scheduled_at: string
  source_timezone: string
  customer_timezone: string
  customer_local_datetime: string
  china_local_datetime: string
  utc_datetime: string
  /** Customer local calendar date minus source local calendar date. */
  day_offset: number
  tzdata_version: string
}

export interface ApiErrorDetail {
  field?: string
  options?: DstTimeOption[]
  allowed_offsets?: string[]
  [key: string]: unknown
}

export interface ApiError {
  code: string
  message: string
  details?: ApiErrorDetail
  retryable: boolean
}

export interface ApiResponse<T> {
  success: boolean
  data: T | null
  error: ApiError | null
  request_id: string
  timestamp: string
}

/** Request preview for the later /api/customer/time-check endpoint. */
export interface TimeCheckRequestPreview {
  customer_id: string
  scheduled_at: string
  source_timezone: string
  customer_timezone: string
}

export type RuleStatus = 'BLUE' | 'YELLOW' | 'RED' | 'UNKNOWN'
export type DataQuality = 'verified' | 'partial' | 'unknown'

/** A real rule result is only populated from the backend rule engine. */
export interface ContactTimingResult {
  status: RuleStatus
  data_quality: DataQuality
  reasons: string[]
  checked_at?: string
}


export interface ContactCheckRequest {
  customer_id: string
  scheduled_at: string
  source_timezone: string
  customer_timezone: string
}
export interface ContactDataSource {
  name: string
  source_type?: string
  region?: string
  verified_at?: string | null
  [key: string]: unknown
}
export interface ContactCheckData extends ContactTimingResult {
  check_id: string
  customer_id: string
  missing_data: string[]
  reason_codes: string[]
  scheduled_at: string
  customer_local_datetime: string
  customer_timezone: string
  china_local_datetime: string
  rule_version: string
  evaluated_at: string
  data_sources: ContactDataSource[]
  degradation: { is_degraded: boolean; services_unavailable: string[] }
  is_demo: boolean
  recommended_windows: Array<Record<string, unknown>>
  window_unavailable_reason: string | null
  explanation: string
  advice: string | null
}
