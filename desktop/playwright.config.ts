import { defineConfig } from "@playwright/test";
import { join, resolve } from "node:path";
import { tmpdir } from "node:os";

const pythonExecutable = process.env.PLAYWRIGHT_PYTHON
  || (process.platform === "win32" ? ".venv\\Scripts\\python.exe" : ".venv/bin/python");

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  workers: process.env.CI ? 2 : 4,
  use: {
    baseURL: "http://127.0.0.1:4173",
    browserName: "chromium",
    headless: true,
  },
  webServer: [
    {
      command: `"${pythonExecutable}" scripts/start_playwright_api.py`,
      cwd: resolve(__dirname, ".."),
      url: "http://127.0.0.1:8001/health",
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        OMNIS_DATABASE_PATH: join(tmpdir(), `omnis-playwright-data-${process.pid}`, "omnis.db"),
        OMNIS_MEMORY_VECTOR_BACKEND: "in_memory",
        OMNIS_PROJECTS_ROOT: join(tmpdir(), `omnis-playwright-projects-${process.pid}`),
        OMNIS_SYNTHESIS_MODE: process.env.OMNIS_E2E_LIVE_OLLAMA === "1" ? "ollama" : "deterministic",
      },
    },
    {
      command: "npx vite --host 127.0.0.1 --port 4173",
      url: "http://127.0.0.1:4173",
      reuseExistingServer: false,
      timeout: 30_000,
      env: {
        VITE_API_URL: "http://127.0.0.1:8001",
      },
    },
  ],
});
