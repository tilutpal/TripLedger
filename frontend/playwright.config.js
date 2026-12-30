import { defineConfig } from "@playwright/test";
import { existsSync } from "node:fs";
const win = process.platform === "win32";
const channel = process.env.TRIPLEDGER_BROWSER_CHANNEL;
const chrome = "C:/Program Files/Google/Chrome/Application/chrome.exe";
const edge = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const python = win ? "..\\.venv\\Scripts\\python.exe" : "../.venv/bin/python";
const baseURL = "http://127.0.0.1:5191";
export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  timeout: 90000,
  expect: { timeout: 9000 },
  use: {
    baseURL,
    channel,
    actionTimeout: 10000,
    launchOptions: {
      executablePath:
        win && !channel
          ? existsSync(chrome)
            ? chrome
            : existsSync(edge)
              ? edge
              : undefined
          : undefined,
      chromiumSandbox: true,
    },
    screenshot: "only-on-failure",
  },
  webServer: [
    {
      command: python + " e2e_server.py",
      cwd: "../backend",
      url: "http://127.0.0.1:8191/api/health",
      timeout: 60000,
    },
    {
      command: "npm run dev -- --port 5191",
      url: baseURL,
      env: { API_TARGET: "http://127.0.0.1:8191" },
    },
  ],
});
