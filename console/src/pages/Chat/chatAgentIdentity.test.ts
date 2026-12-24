import { describe, expect, it } from "vitest";
import type { TFunction } from "i18next";
import {
  resolveChatAgentIdentity,
  resolveChatColorPrimary,
} from "./chatAgentIdentity";

const t = ((_key: string, fallback?: string) =>
  fallback ?? "Dr.Claw") as unknown as TFunction;

describe("chatAgentIdentity", () => {
  it("uses Dr.Claw doctor avatar and nick for default agent", () => {
    expect(resolveChatAgentIdentity("default", [], t)).toEqual({
      nick: "Dr.Claw",
      avatarSrc: "/avatar.png",
    });
  });

  it("generates medical-blue letter SVG avatar for custom agents", () => {
    const identity = resolveChatAgentIdentity(
      "cardiology",
      [
        {
          id: "cardiology",
          name: "心内助手",
          description: "心内科专科助手",
          workspace_dir: "/app/working/workspaces/cardiology",
          enabled: true,
          backend: "qwenpaw",
        },
      ],
      t,
      "#2657C9",
    );
    expect(identity.nick).toBe("心内助手");
    expect(identity.avatarSrc).toContain("data:image/svg+xml,");
    expect(decodeURIComponent(identity.avatarSrc)).toContain("#2657C9");
    expect(decodeURIComponent(identity.avatarSrc)).toContain("心");
  });

  it("resolves primary color with #2657C9 default", () => {
    expect(resolveChatColorPrimary()).toBe("#2657C9");
    expect(resolveChatColorPrimary("#123456")).toBe("#123456");
  });
});
