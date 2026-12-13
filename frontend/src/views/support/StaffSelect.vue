<script setup lang="ts" generic="T extends string | number">
import { useId } from 'vue'
import {
  SelectContent, SelectIcon, SelectItem, SelectItemIndicator, SelectItemText, SelectPortal,
  SelectRoot, SelectTrigger, SelectValue, SelectViewport,
} from 'reka-ui'

const model = defineModel<T>({ required: true })
defineProps<{
  label: string
  options: readonly { value: T; label: string }[]
  placeholder?: string
  disabled?: boolean
  required?: boolean
}>()
const labelId = useId()
</script>

<template>
  <div class="staff-select">
    <span :id="labelId" class="staff-select-label">{{ label }}</span>
    <SelectRoot v-model="model" :disabled="disabled" :required="required">
      <SelectTrigger class="staff-select-trigger" :aria-labelledby="labelId">
        <span class="staff-select-current">
          <slot name="prefix" :value="model" />
          <SelectValue class="staff-select-value" :placeholder="placeholder" />
        </span>
        <SelectIcon class="staff-select-chevron" aria-hidden="true">
          <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5"
            stroke-linecap="round" stroke-linejoin="round"><path d="m4 6 4 4 4-4" /></svg>
        </SelectIcon>
      </SelectTrigger>
      <SelectPortal to=".support-shell">
        <SelectContent class="staff-select-menu" position="popper" :side-offset="6" :collision-padding="12" align="start">
          <SelectViewport class="staff-select-viewport">
            <SelectItem v-for="option in options" :key="option.value" :value="option.value" class="staff-select-option">
              <SelectItemText class="staff-select-option-text">
                <slot name="prefix" :value="option.value" />{{ option.label }}
              </SelectItemText>
              <SelectItemIndicator class="staff-select-check">
                <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7"
                  stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m3.5 8 3 3 6-6" /></svg>
              </SelectItemIndicator>
            </SelectItem>
          </SelectViewport>
        </SelectContent>
      </SelectPortal>
    </SelectRoot>
  </div>
</template>

<style scoped>
.staff-select { min-width: 0; width: 100%; }
.staff-select-label { display: block; color: var(--staff-muted); font-size: 14px; }
.support-shell button.staff-select-trigger {
  display: flex; align-items: center; justify-content: space-between; gap: 10px; width: 100%;
  min-height: 42px; margin: 5px 0 0; padding: 8px 11px; text-align: start; font: inherit;
  border: 1px solid var(--edge); border-radius: 8px; background: var(--staff-panel); color: var(--staff-ink);
  transition: border-color var(--staff-fast), background var(--staff-fast);
}
.support-shell button.staff-select-trigger:hover:not(:disabled),
.support-shell button.staff-select-trigger[data-state='open'] { background: var(--soft); border-color: var(--staff-muted); }
.support-shell button.staff-select-trigger:disabled { opacity: .58; cursor: default; }
.staff-select-trigger[data-placeholder] .staff-select-value { color: var(--staff-muted); }
.staff-select-value { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.staff-select-current,.staff-select-option-text { display: flex; align-items: center; gap: 8px; min-width: 0; }
.staff-select-chevron, .staff-select-check { display: inline-flex; align-items: center; color: var(--staff-muted); flex: none; }
.staff-select-chevron svg, .staff-select-check svg { width: 16px; height: 16px; }
.staff-select-chevron { transition: transform var(--staff-fast); }
.staff-select-trigger[data-state='open'] .staff-select-chevron { transform: rotate(180deg); }
:global(.support-shell .staff-select-menu) {
  z-index: 120; min-width: max(145px, var(--reka-select-trigger-width)); width: max-content;
  max-width: var(--reka-select-content-available-width);
  max-height: min(19rem, var(--reka-select-content-available-height));
  display: flex; overflow: hidden; background: var(--staff-panel); border: 1px solid var(--edge); border-radius: 11px;
  color: var(--staff-ink); box-shadow: 0 8px 22px #18243a1a;
  transform-origin: var(--reka-select-content-transform-origin);
  animation: staff-select-open var(--staff-fast) var(--staff-enter);
}
:global(.support-shell .staff-select-viewport) { min-height: 0; min-width: 0; padding: 5px; }
.staff-select-option {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  min-height: 36px; padding: 7px 9px; border-radius: 6px; cursor: pointer; outline: none;
}
.staff-select-option + .staff-select-option { margin-top: 2px; }
.staff-select-option[data-highlighted] { background: var(--hover); outline: 1px solid var(--edge); outline-offset: -1px; }
.staff-select-option[data-state='checked'] { background: var(--soft); color: var(--staff-ink); }
.staff-select-option-text { overflow-wrap: anywhere; white-space: pre-wrap; }
.staff-select-check { color: var(--staff-ink); }
.resource-search .staff-select { flex: 0 1 auto; min-width: 9rem; width: auto; max-width: 100%; }
@keyframes staff-select-open {
  from { opacity: 0; transform: scale(.98); }
}
</style>
