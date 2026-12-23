import { describe, it, expect } from "vitest";
import { providerIcon } from "./providerIcon";

describe("providerIcon (Dr.Claw offline mode)", () => {
  it("returns bundled asset for agentscope-platform", () => {
    const url = providerIcon("agentscope-platform");
    expect(typeof url).toBe("string");
    expect(url.length).toBeGreaterThan(0);
    expect(url.startsWith("https://")).toBe(false);
  });

  it("returns empty string for external providers so ProviderIcon uses offline letter avatars", () => {
    const externalProviders = [
      "openai",
      "deepseek",
      "dashscope",
      "ollama",
      "qwenpaw-local",
      "unknown-provider",
      "",
    ];
    for (const p of externalProviders) {
      expect(providerIcon(p)).toBe("");
    }
  });
});
