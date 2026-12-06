import dayjs from 'dayjs'
import utc from 'dayjs/plugin/utc'
import timezone from 'dayjs/plugin/timezone'

const SOURCE_TIMEZONE = 'Asia/Shanghai'
const INPUT_FORMAT = 'YYYY-MM-DDTHH:mm'

dayjs.extend(utc)
dayjs.extend(timezone)

export type BeijingTimePreset = 'now' | 'half-hour' | 'tomorrow-morning'

export function getBeijingTimeInput(preset: BeijingTimePreset, instant = new Date()): string {
  const now = dayjs(instant).tz(SOURCE_TIMEZONE)
  if (preset === 'half-hour') return now.add(30, 'minute').format(INPUT_FORMAT)
  if (preset === 'tomorrow-morning') return now.add(1, 'day').hour(9).minute(0).format(INPUT_FORMAT)
  return now.format(INPUT_FORMAT)
}

/** Produce the initial datetime-local value in Beijing wall time. */
export function getCurrentBeijingInput(): string {
  return getBeijingTimeInput('now')
}

/** Validate an IANA timezone using the browser's timezone database. */
export function isValidTimezone(value: string): boolean {
  const timezoneName = value.trim()
  if (!timezoneName) return false

  try {
    new Intl.DateTimeFormat('en-US', { timeZone: timezoneName }).format(0)
    return true
  } catch {
    return false
  }
}
