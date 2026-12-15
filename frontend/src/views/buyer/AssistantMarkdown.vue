<script setup lang="ts">
import { computed } from 'vue'
import MarkdownIt from 'markdown-it'

const props = defineProps<{ text: string }>()
const markdown = new MarkdownIt({ html: false, breaks: true })
markdown.disable('image')
const defaultLink = markdown.renderer.rules.link_open
markdown.renderer.rules.link_open = (tokens, index, options, env, self) => {
  tokens[index].attrSet('target', '_blank')
  tokens[index].attrSet('rel', 'noopener noreferrer')
  return defaultLink?.(tokens, index, options, env, self) ?? self.renderToken(tokens, index, options)
}
const html = computed(() => markdown.render(props.text))
</script>

<template><div class="reply-markdown" v-html="html"></div></template>

<style scoped>
.reply-markdown { min-width:0; color:var(--ink); font-size:14px; line-height:1.75; overflow-wrap:anywhere; }
.reply-markdown :deep(:first-child) { margin-top:0; }
.reply-markdown :deep(:last-child) { margin-bottom:0; }
.reply-markdown :deep(p) { margin:0.65em 0; }
.reply-markdown :deep(h1),.reply-markdown :deep(h2),.reply-markdown :deep(h3),.reply-markdown :deep(h4),.reply-markdown :deep(h5),.reply-markdown :deep(h6) { margin:1em 0 0.35em; line-height:1.35; font-size:1.05em; letter-spacing:normal; }
.reply-markdown :deep(h1),.reply-markdown :deep(h2) { font-size:1.25em; }
.reply-markdown :deep(p > strong:first-child) { color:var(--ink); }
.reply-markdown :deep(ul),.reply-markdown :deep(ol) { padding-inline-start:1.6em; margin:0.5em 0; }
.reply-markdown :deep(li + li) { margin-top:0.3em; }
.reply-markdown :deep(hr) { border:0; border-top:1px solid var(--edge); }
.reply-markdown :deep(blockquote) { margin:0.7em 0; padding:0.35em 0.8em; border-inline-start:2px solid var(--edge); background:var(--soft); color:var(--subtle); }
.reply-markdown :deep(a) { color:var(--blue); text-decoration:underline; }
.reply-markdown :deep(pre),.reply-markdown :deep(code) { background:var(--soft); border-radius:5px; font-family:Consolas,monospace; font-size:0.92em; }
.reply-markdown :deep(code) { padding:2px 4px; }
.reply-markdown :deep(pre) { padding:9px; overflow:auto; }
.reply-markdown :deep(pre code) { padding:0; }
.reply-markdown :deep(table) { display:block; max-width:100%; margin:0.7em 0; overflow:auto; border-collapse:collapse; }
.reply-markdown :deep(th),.reply-markdown :deep(td) { min-width:76px; max-width:360px; padding:7px 9px; border:1px solid var(--edge); text-align:left; vertical-align:top; overflow-wrap:anywhere; word-break:normal; }
.reply-markdown :deep(tbody tr:nth-child(even)) { background:var(--soft); }
.reply-markdown :deep(th) { background:var(--soft); }
</style>
