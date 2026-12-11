import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Port 5173 must match the Entra SPA redirect URI http://localhost:5173/ and the API CORS list.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, strictPort: true },
});
