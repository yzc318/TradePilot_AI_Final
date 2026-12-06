<script setup lang="ts">
/** Copy into existing Vue 3 app; it is deliberately display-only.
 * Parent must load /api/customer/time-check through its authenticated backend.
 * AI suggestions NEVER change the status card or recommended windows.
 */
import { computed } from 'vue'
import type { TimeCheckMachineV11, Day4Advice } from './day4.types'
const props = defineProps<{
  check: TimeCheckMachineV11
  advice?: Day4Advice | null
}>()
const label = {BLUE:'可考虑联系',YELLOW:'谨慎处理',RED:'暂不适合联系',UNKNOWN:'资料不足'}
const needsAttention = computed(() => props.check.data_quality !== 'verified')
const consistentAdvice = computed(() =>
  props.advice?.check_id === props.check.check_id &&
  props.advice?.status === props.check.status &&
  props.advice?.data_quality === props.check.data_quality ? props.advice : null)
</script>
<template>
  <section class="tp-card" aria-label="联系时间规则判断">
    <div class="tp-head">
      <div>
        <small>来自后端规则引擎 · {{ check.rule_version }}</small>
        <h3 :class="['tp-status', check.status.toLowerCase()]">{{ check.status }} · {{ label[check.status] }}</h3>
      </div>
      <span class="tp-quality">数据质量：{{ check.data_quality }}</span>
    </div>
    <p v-if="needsAttention" class="tp-warning">有资料尚未完整核验，不代表可以直接联系。</p>
    <div class="tp-clock-grid">
      <div><small>客户当地时间</small><strong>{{ check.customer_local_datetime ?? '未核实' }}</strong><small>{{ check.customer_timezone ?? '时区未知' }}</small></div>
      <div><small>中国时间</small><strong>{{ check.china_local_datetime ?? '未核实' }}</strong><small>Asia/Shanghai</small></div>
    </div>
    <h4>判断依据</h4>
    <ul><li v-for="(text, i) in check.reasons" :key="i">{{ text }}</li></ul>
    <div v-if="check.missing_data.length" class="tp-warning">待核实：{{ check.missing_data.join('、') }}</div>
    <h4>建议候选窗口（后端生成）</h4>
    <ul v-if="check.recommended_windows.length">
      <li v-for="(window,i) in check.recommended_windows" :key="i">
        {{ window.customer_local_start ?? window.start_at }} — {{ window.customer_local_end ?? window.end_at }}
        （{{ window.status }} / {{ window.data_quality }}）
      </li>
    </ul>
    <p v-else>{{ check.window_unavailable_reason ?? '尚无可核验的推荐时段' }}</p>
    <template v-if="consistentAdvice">
      <h4>解释（不参与规则判断）</h4>
      <p>{{ consistentAdvice.explanation }}</p>
      <p v-if="consistentAdvice.ai_narrative" class="tp-aux">AI 补充：{{ consistentAdvice.ai_narrative }}</p>
      <p v-if="consistentAdvice.generation_source === 'TEMPLATE'" class="tp-warning">
        AI 暂不可用，已切换为基础说明；原始规则不受影响。
      </p>
    </template>
    <p v-else-if="advice" class="tp-warning">解释快照与当前规则不一致，已隐藏解释。</p>
  </section>
</template>
<style scoped>
.tp-card{border:1px solid #bdd5e7;border-radius:16px;padding:20px;background:#fff;color:#173550;font-family:system-ui,-apple-system,"Noto Sans SC",sans-serif;max-width:950px}
.tp-head{display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap}
.tp-head small,.tp-clock-grid small{display:block;font-size:.78rem;color:#668096}
.tp-status{margin:6px 0 12px;font-size:1.45rem;font-weight:750}
.tp-status.red{color:#bd3343}.tp-status.yellow{color:#aa7000}.tp-status.blue{color:#08744a}.tp-status.unknown{color:#566a87}
.tp-quality{padding:6px 12px;background:#edf5fd;border-radius:20px;font-size:.82rem}
.tp-clock-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:14px 0}
.tp-clock-grid>div{background:#f0f6fc;border-radius:12px;padding:14px}
.tp-clock-grid strong{display:block;margin:7px 0;overflow-wrap:anywhere;font-size:.96rem}
.tp-warning{background:#fff5e3;color:#704b00;padding:9px 12px;border-radius:8px;font-size:.91rem}
.tp-aux{color:#47667b;font-size:.94rem}
h4{margin:17px 0 7px;font-size:1rem}ul{margin:7px 0 10px;padding-left:20px}li{margin:5px 0}
</style>
