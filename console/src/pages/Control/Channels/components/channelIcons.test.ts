import { describe, it, expect } from "vitest";
import {
  getChannelIconUrl,
  getChannelLetterColor,
  CHANNEL_DEFAULT_ICON_URL,
} from "./channelIcons";

describe("getChannelIconUrl (Dr.Claw offline mode)", () => {
  it("returns empty string for known channels so ChannelIcon uses local letter avatars", () => {
    expect(getChannelIconUrl("dingtalk")).toBe("");
    expect(getChannelIconUrl("discord")).toBe("");
    expect(getChannelIconUrl("openim")).toBe("");
  });

  it("returns CHANNEL_DEFAULT_ICON_URL for unknown channel", () => {
    const url = getChannelIconUrl("unknown_channel");
    expect(url).toBe(CHANNEL_DEFAULT_ICON_URL);
  });

  it("CHANNEL_DEFAULT_ICON_URL is empty string in offline mode", () => {
    expect(CHANNEL_DEFAULT_ICON_URL).toBe("");
  });
});

describe("getChannelLetterColor", () => {
  it("returns predefined Dr.Claw primary color '#2657C9' for 'console' and '#1C64F2' for 'openim'", () => {
    expect(getChannelLetterColor("console")).toBe("#2657C9");
    expect(getChannelLetterColor("openim")).toBe("#1C64F2");
  });

  it("returns predefined color '#5865F2' for known channel 'discord'", () => {
    expect(getChannelLetterColor("discord")).toBe("#5865F2");
  });

  it("returns a color string starting with '#' for unknown channel 'my_custom_bot'", () => {
    const color = getChannelLetterColor("my_custom_bot");
    expect(typeof color).toBe("string");
    expect(color).toMatch(/^#/);
  });

  it("returns the same color on repeated calls for the same unknown channel (deterministic hash)", () => {
    const color1 = getChannelLetterColor("my_custom_bot");
    const color2 = getChannelLetterColor("my_custom_bot");
    expect(color1).toBe(color2);
  });
});
