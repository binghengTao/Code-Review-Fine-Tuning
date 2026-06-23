<script setup lang="ts">
import type { TreeNode } from '../types'

defineProps<{ nodes: TreeNode[] }>()

interface ElementTreeNode {
  label: string
  children?: ElementTreeNode[]
  raw: TreeNode
}

function toTreeData(nodes: TreeNode[]): ElementTreeNode[] {
  return nodes.map((node) => ({
    label: node.type === 'file' ? `${node.name} · ${node.line_count}行` : node.name,
    id: node.path,
    children: node.children?.length ? toTreeData(node.children) : undefined,
    raw: node,
  }))
}
</script>

<template>
  <el-tree :data="toTreeData(nodes)" default-expand-all node-key="id" class="tree-card" />
</template>
