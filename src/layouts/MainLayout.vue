<script setup lang="ts">
import { RouterLink, RouterView } from 'vue-router'
</script>

<template>
  <div class="trade-shell">
    <header class="trade-header">
      <RouterLink to="/" class="trade-brand" aria-label="TradePilot AI 首页">
        <span class="trade-mark" aria-hidden="true">那</span>
        <span>TradePilot</span>
      </RouterLink>
      <nav class="trade-nav" aria-label="主导航">
        <RouterLink :to="{ name: 'contact-timing' }">联系时间</RouterLink>
        <RouterLink :to="{ name: 'customers' }">客户管理</RouterLink>
        <RouterLink :to="{ name: 'customer-workspace' }">记忆与历史</RouterLink>
        <RouterLink :to="{ name: 'deal-reviews' }">成交经验</RouterLink>
        <RouterLink :to="{ name: 'inquiries' }">AI 智能询盘</RouterLink>
        <RouterLink :to="{ name: 'quotes' }">智能报价</RouterLink>
        <RouterLink :to="{ name: 'market' }">海外商务情报</RouterLink>
        <a href="/assets/knowledge/index.html">企业知识库</a>
        <a href="/guide/">使用教程</a>
      </nav>
      <a class="trade-ai-settings" href="/assets/ai-settings/index.html">AI 配置与额度</a>
    </header>

    <main class="trade-content">
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.trade-shell {
  --paper: #f6f9ff;
  --paper-light: #ffffff;
  --paper-muted: #edf4ff;
  --ink: #17283a;
  --muted: #485d75;
  --line: #dce6f3;
  --accent: #2459bd;
  --accent-dark: #17458f;
  --type-title: 32px;
  --type-body: 16px;
  --type-meta: 14px;
  --blue: var(--accent);
  --blue-dark: var(--accent-dark);
  --surface: var(--paper-light);
  --surface-soft: var(--paper-muted);
  min-height: 100vh;
  background: var(--paper);
  color: var(--ink);
  font-size: var(--type-body);
}
.trade-header {
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  min-height: 68px;
  gap: 24px;
  padding: 0 clamp(18px, 4vw, 56px);
  border-bottom: 1px solid var(--line);
  background: var(--paper-light);
}
.trade-brand {
  display: inline-flex;
  align-items: center;
  gap: 11px;
  width: fit-content;
  color: var(--ink);
  font-size: var(--type-body);
  font-weight: 700;
  letter-spacing: -.5px;
  text-decoration: none;
}
.trade-mark {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: var(--accent);
  color: #ffffff;
  font-weight: 700;
}
.trade-nav { display: flex; align-items: center; gap: 5px; }
.trade-nav a {
  padding: 8px 12px;
  border-radius: 7px;
  color: var(--muted);
  font-size: var(--type-body);
  white-space: nowrap;
  text-decoration: none;
}
.trade-nav a:hover { color: var(--ink); background: var(--paper-muted); }
.trade-nav a.router-link-exact-active { color: var(--accent-dark); background: var(--paper-muted); font-weight: 700; }
.trade-environment { justify-self: end; color: var(--muted); font-size: var(--type-meta); white-space: nowrap; }
.trade-content { max-width: 1220px; margin: 0 auto; padding: clamp(32px, 6vw, 74px) clamp(18px, 5vw, 52px) 64px; }

.trade-content :deep(h1) { color: var(--ink); font-size: var(--type-title); }
.trade-content :deep(:is(h2, h3, .button, .field-control, .field-label)) { font-size: var(--type-body); }
.trade-content :deep(:is(small, .subtitle, .eyebrow, .text-button, .form-error, .context-note, .state-box p)) {
  font-size: var(--type-meta);
}
.trade-content :deep(.subtitle) { color: var(--muted); }
.trade-content :deep(.panel) { border-color: var(--line); box-shadow: none; }
.trade-content :deep(.button-primary) { background: var(--accent); border-color: var(--accent); box-shadow: none; }
.trade-content :deep(.button-primary:not(:disabled):hover) { background: var(--accent-dark); border-color: var(--accent-dark); }
.trade-content :deep(.field-control:focus) { border-color: var(--accent); box-shadow: 0 0 0 3px #dce9ff; }
.trade-shell :deep(:focus-visible) { outline: 2px solid var(--accent); outline-offset: 3px; }

@media (max-width: 1100px) {
  .trade-header { grid-template-columns: minmax(0, 1fr) auto; gap: 7px 14px; padding-block: 12px 8px; }
  .trade-nav { grid-area: 2 / 1 / auto / -1; flex-wrap: wrap; }
  .trade-environment { grid-area: 1 / 2; }
  .trade-content { padding-top: 30px; }
}
</style>
