// 对照原 TradePilot_AI 前端 src/types/time.ts。
// 本文件仅定义展示返回值；不得从浏览器调用后端内部接口。
export type RuleStatus = 'BLUE' | 'YELLOW' | 'RED' | 'UNKNOWN'
export type DataQuality = 'verified' | 'partial' | 'unknown'

export interface ImmutableTimeFactsV1 {
  checked_at: string | null
  local_datetime: string | null
  timezone: string | null
  utc_datetime: string | null
  utc_offset: string | null
  source_datetime: string | null
  source_timezone: string | null
  requested_local_datetime: string | null
  time_resolution: 'valid' | 'ambiguous' | 'nonexistent' | 'unknown' | null
  dst_state: 'dst' | 'standard' | 'not_applicable' | 'unknown' | null
  dst_fold: 0 | 1 | null
  crosses_date: boolean | null
  rule_effective_at: string | null
  rule_expires_at: string | null
  rule_time_state: 'effective' | 'not_yet_effective' | 'expired' | 'unknown' | null
}

export interface AiExplanationV1 {
  time_facts: Readonly<ImmutableTimeFactsV1>
  status: RuleStatus
  data_quality: DataQuality
  summary: string
  reason_texts: string[]
  reason_codes: string[]
  evidence: {code: string; detail: string; source: string; verified?: boolean}[]
  recommendation: string
  warnings: string[]
  checked_at: string | null
  local_datetime: string | null
  timezone: string | null
  rule_version: string | null
  ai_narrative: string | null
  generator: 'model' | 'template'
  fallback_code: string | null
}

// 示例业务聚合响应，应由可信后端返回。
// rule_result 的状态是唯一权威状态，explanation 仅做辅助展示。
export interface TimeCheckWithExplanation {
  rule_result: {
    status: RuleStatus
    data_quality: DataQuality
    reasons: string[]
    checked_at?: string
  }
  explanation: AiExplanationV1
}
