<script setup lang="ts">
import type { RuleStatus } from '../types/time'
import { ruleStatusLabels } from '../utils/ruleStatus'

defineProps<{ status: RuleStatus }>()
</script>

<template>
  <span class="rule-status-label" :data-status="status">{{ ruleStatusLabels[status] }}</span>
</template>
