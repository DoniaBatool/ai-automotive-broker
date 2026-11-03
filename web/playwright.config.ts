import { defineConfig, devices } from "@playwright/test"

// E2E: starts the real FastAPI backend (fresh SQLite DB, fake demo
// dealers) and the production build of web/, then drives a browser.
// Run from web/:  pnpm e2e   (the Python env with the backend's
// requirements must be active; override the interpreter with E2E_PYTHON).
const API_PORT = 8100
const WEB_PORT = 3100
const PY = process.env.E2E_PYTHON ?? "python"

export const E2E_ADMIN = { email: "e2e-admin@example.com", password: "e2e-password-123" }

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"]],
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    trace: "retain-on-failure",
    ...(process.env.PLAYWRIGHT_CHROMIUM_PATH
      ? { launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM_PATH } }
      : {}),
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] }, testIgnore: /mobile\.spec\.ts/ },
    { name: "mobile", use: { ...devices["Pixel 7"] }, testMatch: /mobile\.spec\.ts/ },
  ],
  webServer: [
    {
      command: `rm -f e2e.db && ${PY} -m app.cli create-admin && ${PY} -m app.cli seed-demo && ${PY} -m uvicorn app.main:app --port ${API_PORT}`,
      cwd: "..",
      url: `http://127.0.0.1:${API_PORT}/health`,
      timeout: 120_000,
      reuseExistingServer: false,
      env: {
        DATABASE_URL: "sqlite+aiosqlite:///./e2e.db",
        ADMIN_EMAIL: E2E_ADMIN.email,
        ADMIN_INITIAL_PASSWORD: E2E_ADMIN.password,
        COOKIE_SECURE: "false",
        WEB_ORIGIN: `http://localhost:${WEB_PORT}`,
        APP_SECRET_KEY: "e2e-only-secret",
        INTAKE_MIN_FILL_SECONDS: "0",
        INTAKE_RATE_LIMIT: "100/minute",
        LOGIN_RATE_LIMIT: "100/minute",
        RUN_SCHEDULER: "false",
        OPENAI_API_KEY: "",
        SENDGRID_API_KEY: "",
      },
    },
    {
      command: `pnpm exec next build && pnpm exec next start -p ${WEB_PORT}`,
      url: `http://localhost:${WEB_PORT}/login`,
      timeout: 240_000,
      reuseExistingServer: false,
      env: { API_BASE_URL: `http://127.0.0.1:${API_PORT}` },
    },
  ],
})
