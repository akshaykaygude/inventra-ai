import { resolve } from "node:path";
import { defineConfig } from "@playwright/test";
const apiPort = process.env.INVENTRA_E2E_API_PORT || "8000";
const frontendPort = process.env.INVENTRA_E2E_FRONTEND_PORT || "5173";
const frontendUrl = "http://127.0.0.1:" + frontendPort;
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  webServer:
    process.env.INVENTRA_E2E_MANAGED === "1"
      ? [
          {
            command:
              "python -m uvicorn inventra_ai.main:app --host 127.0.0.1 --port " +
              apiPort,
            cwd: "..",
            env: {
              INVENTRA_GENAI_CONFIG: resolve("../configs/genai/demo.toml"),
              INVENTRA_GENAI_OPENAI_API_KEY: "",
              INVENTRA_AUTOMATION_ENABLED: "true",
              INVENTRA_AUTOMATION_EXTERNAL_DELIVERY: "false",
            },
            url: "http://127.0.0.1:" + apiPort + "/api/v1/health/ready",
            reuseExistingServer: false,
          },
          {
            command: "npm run dev -- --port " + frontendPort + " --strictPort",
            url: frontendUrl,
            reuseExistingServer: false,
            env: { INVENTRA_API_TARGET: "http://127.0.0.1:" + apiPort },
          },
        ]
      : undefined,
  use: {
    baseURL: process.env.INVENTRA_E2E_URL || frontendUrl,
    channel: process.env.INVENTRA_E2E_BROWSER || undefined,
    screenshot: "only-on-failure",
    trace: "off",
  },
});
