<script setup lang="ts">
import Button from '../../components/tailadmin/ui/button/Button.vue'
import Dialog from '../../components/tailadmin/ui/dialog/Dialog.vue'
import DialogClose from '../../components/tailadmin/ui/dialog/DialogClose.vue'
import DialogContent from '../../components/tailadmin/ui/dialog/DialogContent.vue'
import DialogDescription from '../../components/tailadmin/ui/dialog/DialogDescription.vue'
import DialogFooter from '../../components/tailadmin/ui/dialog/DialogFooter.vue'
import DialogHeader from '../../components/tailadmin/ui/dialog/DialogHeader.vue'
import DialogTitle from '../../components/tailadmin/ui/dialog/DialogTitle.vue'

defineProps<{ title: string; wide?: boolean; nested?: boolean; ticket?: boolean; drawer?: boolean;
  description?: string; closeLabel?: string }>()
const emit = defineEmits<{ close: [] }>()
const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null

function restoreFocus(event: Event) {
  event.preventDefault()
  if (opener?.isConnected) opener.focus({ preventScroll: true })
}
</script>

<template>
  <Dialog :open="true" @update:open="open => { if (!open) emit('close') }">
    <DialogContent portal-target=".support-shell"
      :overlay-class="nested ? 'z-[110]' : undefined"
      :class="['support-dialog', ticket && 'support-ticket-dialog', wide && 'support-dialog-wide',
        drawer && 'support-side-drawer', nested && 'z-[111]']"
      @interact-outside="event => { if (!drawer) event.preventDefault() }" @close-auto-focus="restoreFocus">
      <DialogHeader class="pe-10">
        <DialogTitle class="flex flex-wrap items-center gap-2">{{ title }} <slot name="badge" /></DialogTitle>
        <DialogDescription v-if="description">{{ description }}</DialogDescription>
        <DialogDescription v-else class="sr-only">{{ title }}详情</DialogDescription>
      </DialogHeader>
      <div class="support-dialog-body"><slot /></div>
      <DialogFooter class="support-dialog-foot border-t border-gray-100">
        <slot name="actions" />
        <DialogClose as-child><Button variant="outline">{{ closeLabel ?? '关闭' }}</Button></DialogClose>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
