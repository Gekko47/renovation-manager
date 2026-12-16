import react from "@vitejs/plugin-react";
import { fileURLToPath } from "url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  test: {
    environment: "jsdom",
    // Coverage instrumentation slows the heavier interaction tests past the
    // Vitest 5s default; keep generous headroom without weakening assertions.
    testTimeout: 15_000,
    include: ["tests/unit/**/*.test.{ts,tsx}", "src/**/*.test.{ts,tsx}"],
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,tsx}"],
      // ADR 0028: exclude only generated API types and test files; never
      // exclude production modules to satisfy the gate.
      exclude: ["src/lib/api/schema.d.ts", "src/**/*.test.{ts,tsx}"],
      reporter: ["text", "json-summary", "json"],
      reportsDirectory: "./coverage",
      thresholds: {
        lines: 70,
      },
    },
  },
});
