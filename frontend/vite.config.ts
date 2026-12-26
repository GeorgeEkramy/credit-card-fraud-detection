/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { readFileSync } from "node:fs";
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

// The service worker keeps a copy of the built files, so it needs their names. The PDF reader is large and not
// everyone needs it: it is kept the first time it is used instead.
const offline: Plugin = {
  name: "service-worker",
  apply: "build",
  generateBundle(_options, bundle) {
    const fixed = ["/", "/check.html", "/theme.js", "/favicon.svg", "/icon-192.png", "/manifest.json"];
    const built = Object.keys(bundle).filter((name) => name.startsWith("assets/") && !/^assets\/pdf[.-]/.test(name));
    const files = JSON.stringify([...fixed, ...built.map((name) => `/${name}`)]);
    const source = readFileSync(new URL("src/sw.js", import.meta.url), "utf8").replace("__FILES__", files);
    this.emitFile({ type: "asset", fileName: "sw.js", source });
  },
};

export default defineConfig({
  plugins: [react(), tailwindcss(), noUploads, offline],
  build: {
    modulePreload: { polyfill: false }, // the polyfill fetches, which the policy above forbids
    rolldownOptions: { input: ["index.html", "check.html"] },
  },
  server: {
    // Same origin in development too, so the refresh cookie works as in production.
    proxy: { "/api": process.env.API_URL ?? "http://127.0.0.1:8000" },
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test/setup.ts",
  },
});
