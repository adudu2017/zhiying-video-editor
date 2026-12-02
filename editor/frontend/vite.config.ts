import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
const target = process.env.EDITOR_API_TARGET || "http://127.0.0.1:5177";
export default defineConfig({
  root: fileURLToPath(new URL(".", import.meta.url)),
  plugins: [react()],
  build: {
    outDir: "../web-dist",
    emptyOutDir: true,
    assetsDir: "editor-assets",
  },
  server: {
    host: "0.0.0.0",
    allowedHosts: (process.env.EDITOR_ALLOWED_HOSTS || "")
      .split(",")
      .map((host) => host.trim())
      .filter((host) => host && host !== "*"),
    port: 5178,
    strictPort: true,
    proxy: Object.fromEntries(
      ["/api", "/static", "/healthz"].map((prefix) => [
        prefix,
        {
          target,
          changeOrigin: true,
          configure(proxy) {
            proxy.on("proxyReq", (request) => {
              if (request.getHeader("origin"))
                request.setHeader("origin", target);
            });
          },
        },
      ]),
    ),
  },
});
