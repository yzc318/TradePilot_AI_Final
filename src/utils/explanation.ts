import type { RuleStatus } from '../types/time'
import { ruleStatusLabels } from './ruleStatus'

export function formatExplanation(value: string): string {
  // The advice response appends a machine-code line, including in saved explanations.
  return value
    .replace(/(^|\s+)缺失数据[：:]\s*[A-Z][A-Z0-9_]*(?:\s*[、，,]\s*[A-Z][A-Z0-9_]*)*[。.]?(?=\s|$)/g, '')
    .replace(/\b(BLUE|YELLOW|RED|UNKNOWN)\b/g, (status) => `「${ruleStatusLabels[status as RuleStatus]}」`)
    .trim()
}
