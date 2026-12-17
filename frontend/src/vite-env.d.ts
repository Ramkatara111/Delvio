/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** The agent's server address, if not http://127.0.0.1:8000 (set in frontend/.env.local). */
  readonly VITE_API_URL?: string
}
