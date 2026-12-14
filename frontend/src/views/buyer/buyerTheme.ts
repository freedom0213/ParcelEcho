import { ref, watch } from 'vue'

const key = 'parcelecho-buyer-theme'
function initialTheme() {
  try { return localStorage.getItem(key) === 'dark' ? 'dark' : 'light' } catch { return 'light' }
}
export const buyerTheme = ref<'light' | 'dark'>(initialTheme())
watch(buyerTheme, value => { try { localStorage.setItem(key, value) } catch { /* Theme still applies for this session. */ } })
export function toggleBuyerTheme() { buyerTheme.value = buyerTheme.value === 'dark' ? 'light' : 'dark' }
