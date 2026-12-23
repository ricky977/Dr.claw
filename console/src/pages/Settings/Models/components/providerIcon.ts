import agentscopePlatformLogo from "./agentscope-platform.png";

/**
 * Local/offline mode: avoid external CDN icon fetches; ProviderIcon falls back
 * cleanly to deterministic letter-avatar icons.
 */
export const providerIcon = (provider: string) => {
  switch (provider) {
    case "agentscope-platform":
      return agentscopePlatformLogo;
    default:
      return "";
  }
};
