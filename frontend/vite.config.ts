/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

// The statement page promises that nothing is uploaded; this makes the browser hold it to that.
const CHECK_PAGE_POLICY =
  "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'none'; form-action 'none'; base-uri 'none'";

const noUploads: Plugin = {
  name: "check-page-policy",
  apply: "build", // the development server needs a connection for hot reload
  transformIndexHtml: (_html, { filename }) =>
    filename.endsWith("check.html")
      ? [{ tag: "meta", attrs: { "http-equiv": "Content-Security-Policy", content: CHECK_PAGE_POLICY }, injectTo: "head-prepend" }]
      : [],
};

// `--mode pages` builds only the statement page, with relative paths, for static hosting.
export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss(), noUploads],
  base: mode === "pages" ? "./" : "/",
  build: {
    modulePreload: { polyfill: false }, // the polyfill fetches, which the policy above forbids
    rolldownOptions: { input: mode === "pages" ? ["check.html"] : ["index.html", "check.html"] },
  },
  server: {
    // Same origin in development too, so the refresh cookie works as in production.
    proxy: { "/api": process.env.API_URL ?? "http://127.0.0.1:8000" },
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test/setup.ts",
  },
}));
