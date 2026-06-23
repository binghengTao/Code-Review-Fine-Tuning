<script setup lang="ts">
// 首页和解析页共用的指标卡，保持展示统一，避免每个页面重复写卡片结构。
defineProps<{
  label: string
  value: string | number
  detail?: string
}>()
</script>

<template>
  <section class="metric-card">
    <span>{{ label }}</span>
    <strong>{{ value }}</strong>
    <small v-if="detail">{{ detail }}</small>
  </section>
</template>
