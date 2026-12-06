import { defineStore } from 'pinia'
import type { ContactCheckData, ContactCheckRequest, TimeCheckRequestPreview } from '../types/time'

export const useTimeCheckStore = defineStore('timeCheck', {
  state: () => ({ preview: null as TimeCheckRequestPreview | null, request: null as ContactCheckRequest | null, result: null as ContactCheckData | null, loading: false, error: '', sequence: 0 }),
  actions: {
    setPreview(payload: TimeCheckRequestPreview) { this.preview = payload; this.request = null; this.result = null; this.error = '' },
    async runCheck(payload: ContactCheckRequest) {
      const ticket = ++this.sequence
      this.request = payload; this.result = null; this.error = ''; this.loading = true
      try {
        const { checkContactTiming } = await import('../api/timeCheck')
        const result = await checkContactTiming(payload)
        if(ticket === this.sequence) this.result = result
      } catch (error) { if(ticket === this.sequence) this.error = error instanceof Error ? error.message : '联系时机判断失败' }
      finally { if(ticket === this.sequence) this.loading = false }
    },
    setResult(result: ContactCheckData) { this.result = result },
    clearPreview() { ++this.sequence; this.preview = null; this.request = null; this.result = null; this.error = ''; this.loading = false },
  },
})
