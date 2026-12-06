import { createRouter, createWebHistory } from 'vue-router'
import MainLayout from '../layouts/MainLayout.vue'
import ContactTimingView from '../views/ContactTimingView.vue'
import CustomerWorkspaceView from '../views/CustomerWorkspaceView.vue'
import CustomerManagementView from '../views/CustomerManagementView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      component: MainLayout,
      children: [
        { path: '', name: 'contact-timing', component: ContactTimingView },
        { path: 'workspace', name: 'customer-workspace', component: CustomerWorkspaceView },
        { path: 'customers', name: 'customers', component: CustomerManagementView },
        { path: 'deal-reviews', name: 'deal-reviews', component: () => import('../views/DealReviewsView.vue') },
        { path: 'inquiries', name: 'inquiries', component: () => import('../views/InquiriesView.vue') },
        { path: 'quotes', name: 'quotes', component: () => import('../views/QuotesView.vue') },
        { path: 'market', name: 'market', component: () => import('../views/MarketView.vue') },
      ],
    },
  ],
  scrollBehavior: () => ({ top: 0 }),
})

export default router
