/** TradePilot AI V1.1 machine JSON contract; API uses snake_case only. */
export type RuleStatus = 'BLUE'|'YELLOW'|'RED'|'UNKNOWN'
export type DataQuality = 'verified'|'partial'|'unknown'
export type GenerationSource = 'MODEL'|'TEMPLATE'

export interface MachineEvidenceV11 {
  evidence_id?: string
  evidence_type: string
  source_type: string
  source_priority?: string
  source_id?: string
  source_name?: string
  source_url?: string | null
  coverage_scope?: string
  verification_status?: 'CONFIRMED'|'UNVERIFIED'|'PENDING'|string
  verified_at?: string | null
  [key:string]: unknown
}
export interface RecommendedWindowV11 {
  start_at: string
  end_at: string
  customer_local_start?: string
  customer_local_end?: string
  status: RuleStatus
  data_quality: DataQuality
  reason_codes: string[]
  evidence?: MachineEvidenceV11[]
}
export interface TimeCheckMachineV11 {
  check_id: string
  customer_id: string
  status: RuleStatus
  data_quality: DataQuality
  reason_codes: string[]
  reasons: string[]
  missing_data: string[]
  evidence: MachineEvidenceV11[]
  data_sources: Record<string,unknown>[]
  recommended_windows: RecommendedWindowV11[]
  window_unavailable_reason: string | null
  scheduled_at: string
  source_timezone: string
  customer_local_datetime: string | null
  customer_timezone: string | null
  china_local_datetime: string | null
  rule_version: string
  tzdata_version: string | null
  evaluated_at: string
}
export interface Day4Advice {
  check_id: string
  customer_id: string
  status: RuleStatus
  data_quality: DataQuality
  reason_codes: string[]
  reasons: string[]
  missing_data: string[]
  evidence: MachineEvidenceV11[]
  recommended_windows: RecommendedWindowV11[]
  window_unavailable_reason: string|null
  explanation: string
  recommendation: string
  ai_narrative: string|null
  opening_message: null
  generation_source: GenerationSource
  fallback_code: string|null
  degradation: {is_degraded: boolean; services_unavailable: string[]}
  experience: {state:string;items:Record<string,unknown>[];code?:string|null}
}
/** Frontend must read status from timeCheck, NEVER parse AI narrative to infer it. */
export function getAuthoritativeStatus(check: TimeCheckMachineV11): RuleStatus {
  return check.status
}
