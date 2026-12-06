import { defineStore } from 'pinia'
import type { Customer, CustomerDraft } from '../types/customer'
import { getCustomerList, createCustomer } from '../api/customer'

const customerSelectionKey = 'tradepilot.activeCustomerId'

function readCustomerSelection() {
  try {
    return sessionStorage.getItem(customerSelectionKey) || ''
  } catch {
    return ''
  }
}

export const useCustomerStore = defineStore('customer', {
  state: () => ({
    customers: [] as Customer[],
    loading: false,
    loaded: false,
    activeCustomerId: readCustomerSelection(),
    error: null as string | null,
  }),

  getters: {
    customerCount: (state) => state.customers.length,
    getCustomerById: (state) => (id: string) =>
      state.customers.find((customer) => customer.id === id),
  },

  actions: {
    async loadCustomers(force = false) {
      if (this.loading || (this.loaded && !force)) return

      this.loading = true
      this.error = null
      try {
        this.customers = await getCustomerList()
        this.loaded = true
      } catch (error) {
        this.error = error instanceof Error
          ? error.message
          : '客户列表加载失败，请稍后重试。'
      } finally {
        this.loading = false
      }
    },

    async addCustomer(draft: CustomerDraft, id?: string) {
      const customer = await createCustomer(draft, id)
      if (id) this.updateCustomer(customer)
      else this.customers.unshift(customer)
      return customer
    },

    updateCustomer(customer: Customer) {
      const index = this.customers.findIndex((item) => item.id === customer.id)
      if (index >= 0) this.customers[index] = { ...customer }
    },

    setActiveCustomer(id: string) {
      this.activeCustomerId = id
      try {
        if (id) sessionStorage.setItem(customerSelectionKey, id)
        else sessionStorage.removeItem(customerSelectionKey)
      } catch {
        // The current selection remains available for in-app navigation.
      }
    },

    setCustomers(customers: Customer[]) {
      this.customers = customers
      this.loaded = true
      this.error = null
    },

    setError(message: string | null) {
      this.error = message
    },
  },
})
