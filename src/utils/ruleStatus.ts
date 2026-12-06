import type { RuleStatus } from '../types/time'

export const ruleStatusLabels: Record<RuleStatus, string> = {
  BLUE: '可以考虑联系',
  YELLOW: '建议谨慎联系',
  RED: '暂不适合联系',
  UNKNOWN: '暂无法判断',
}
