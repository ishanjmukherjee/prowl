import react from '@vitejs/plugin-react'
import { build, defineConfig, type Plugin, type Rolldown } from 'vite'

const EARLY = '<script type="module" src="/src/early.ts"></script>'

// Writes src/early.ts and what it imports into the page as a plain script,
// which runs as soon as the HTML arrives. Vite would put it in the app's own
// bundle, and a module would wait for the styles. The dev server leaves it a
// module, which runs before the app.
const inlineEarly: Plugin = {
  name: 'inline-early',
  apply: 'build',
  transformIndexHtml: {
    order: 'pre',
    async handler(html) {
      if (!html.includes(EARLY)) throw new Error(`index.html has no ${EARLY}`)
      const built = await build({
        configFile: false,
        publicDir: false,
        logLevel: 'warn',
        build: { write: false, rolldownOptions: { input: 'src/early.ts', output: { format: 'iife' } } },
      })
      const [{ code }] = (built as Rolldown.RolldownOutput).output
      return html.replace(EARLY, () => `<script>${code.trim()}</script>`)
    },
  },
}

export default defineConfig({
  plugins: [react(), inlineEarly],
  server: { proxy: { '/api': 'http://localhost:8000' } },
})
