import { computed, onScopeDispose, ref, watch } from 'vue'

// Only explicit refreshes replace the content. Quick requests still get one visible spin.
export function useDeskRefresh(reload: () => void, pending: () => boolean) {
  const requested = ref(false)
  const minimum = ref(false)
  const refreshing = computed(() => requested.value && (minimum.value || pending()))
  watch(refreshing, visible => { if (!visible) requested.value = false })
  let timer: ReturnType<typeof setTimeout>
  function refresh() {
    if (refreshing.value) return
    requested.value = minimum.value = true
    timer = setTimeout(() => { minimum.value = false }, 420)
    reload()
  }
  onScopeDispose(() => clearTimeout(timer))
  return { refreshing, refresh }
}
