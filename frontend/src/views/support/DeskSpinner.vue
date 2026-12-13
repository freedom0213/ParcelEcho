<template>
  <div class="desk-spinner" role="status" aria-label="正在刷新"><span /></div>
</template>

<style scoped>
.desk-spinner { display: grid; place-items: center; min-height: 58dvh; }
.desk-spinner span {
  width: 32px; height: 32px; border-radius: 50%; border: 3px solid currentColor;
  border-right-color: transparent; animation: rotate-loader .65s linear infinite;
}
@keyframes rotate-loader { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) {
  .desk-spinner span { animation: none; }
  .desk-spinner::after { content: '正在刷新…'; }
}
</style>
