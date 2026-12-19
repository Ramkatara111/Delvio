import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The agent's server. The website calls /api/... on its own address and Vite passes the calls on,
// so the browser sees one site and sends the login cookie (9d, D-094). AGENT_SERVER changes it (tests).
const agentServer = process.env.AGENT_SERVER ?? 'http://127.0.0.1:8000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // The agent's server only allows this address (CORS, D-063): fail instead of moving to another port.
    port: 5173,
    strictPort: true,
    proxy: { '/api': agentServer }, // also used by `vite preview`
  },
})
