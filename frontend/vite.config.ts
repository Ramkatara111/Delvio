import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // The agent's server only allows this address (CORS, D-063): fail instead of moving to another port.
    port: 5173,
    strictPort: true,
  },
})
