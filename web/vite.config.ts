import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd())
  // Mirror firebase.json's rewrites so the app calls the same paths in dev and prod
  return {
    plugins: [react(), tailwindcss()],
    server: {
      proxy: {
        '/get_': { target: env.VITE_API_BASE_URL, changeOrigin: true },
        '/chart': { target: env.VITE_CHART_SERVICE_URL, changeOrigin: true },
      },
    },
  }
})
