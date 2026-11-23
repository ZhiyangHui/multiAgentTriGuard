<!-- Keep navigation mounted while the router swaps the setup and report views. -->
<template>
  <div class="shell"><aside><div class="brand">TRI<span>GUARD</span></div><p>多智能体安全研究平台</p>
  <nav><RouterLink to="/tasks">实验准备</RouterLink></nav>
  <div class="layers"><p>三层防护架构</p><div>01 · 通信检查</div><div>02 · 工具授权</div><div>03 · 执行隔离</div></div>
  <small>M1 · 本地开发原型</small></aside><main><RouterView /></main></div>
</template>
