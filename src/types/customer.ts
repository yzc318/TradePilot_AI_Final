export interface Customer {
  id: string
  name: string
  company: string
  country: string
  country_code?: 'DE' | 'US' | 'JP'
  region_code?: string
  city_code?: string
  city: string
  region?: string
  timezone: string
  email?: string
  phone?: string
  notes?: string
  contactPreference?: string
  lastContactAt?: string
  isDemo?: boolean
}

export type CustomerDraft = Omit<Customer, 'id'>
