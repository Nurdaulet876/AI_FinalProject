import { existsSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { defineConfig } from "@playwright/test";

// Свои порты и временная база: запущенные вручную серверы и их данные не затрагиваются.
const API = 8100;
const WEB = 5273;
const root = path.resolve(import.meta.dirname, "..");
const venv = path.join(root, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const python = process.env.PYTHON || (existsSync(venv) ? venv : "python");

export default defineConfig({
  testDir: "./e2e",
  use: { baseURL: `http://127.0.0.1:${WEB}` },
  webServer: [
    {
      command: `"${python}" -m uvicorn app.api:app --port ${API}`,
      cwd: root,
      url: `http://127.0.0.1:${API}/openapi.json`,
      env: { LLM_PROVIDER: "fake", DB_PATH: path.join(mkdtempSync(path.join(tmpdir(), "sdai-e2e-")), "e2e.db") },
      reuseExistingServer: false,
    },
    {
      command: `npm run dev -- --host 127.0.0.1 --port ${WEB} --strictPort`,
      url: `http://127.0.0.1:${WEB}`,
      env: { API_URL: `http://127.0.0.1:${API}` },
      reuseExistingServer: false,
    },
  ],
});
