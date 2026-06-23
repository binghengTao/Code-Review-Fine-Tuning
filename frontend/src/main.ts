import { createApp } from 'vue'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import './styles.css'
import App from './App.vue'

// 前端只挂载一个 SPA 根应用；路由由 App 内部的轻量 tab 状态控制，降低演示复杂度。
createApp(App).use(ElementPlus).mount('#app')
