<script setup lang="ts">
// 简化版 diff 展示组件：当前用 pre 保持依赖轻量，后续可替换为 Monaco DiffEditor。
defineProps<{
  diff?: string | null
  fixed?: string
  message?: string | null
}>()
</script>

<template>
  <div class="diff-grid">
    <section class="code-pane">
      <header>Unified Diff</header>
      <pre>{{ diff || message || '暂无diff。选择一个可修复问题后会在这里显示标准补丁。' }}</pre>
    </section>
    <section class="code-pane">
      <header>Fixed Code</header>
      <pre>{{ fixed || '暂无修复后代码。' }}</pre>
    </section>
  </div>
</template>
