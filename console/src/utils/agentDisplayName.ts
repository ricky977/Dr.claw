import type { TFunction } from "i18next";
import type { AgentSummary } from "../api/types/agents";

export const DEFAULT_AGENT_ID = "default";
export const DEFAULT_AGENT_DISPLAY_NAME = "Dr.Claw";

const LEGACY_DEFAULT_PLACEHOLDERS = new Set([
  "Default",
  "Default Agent",
  "Dr.Claw",
  "默认智能体",
]);

/** UI label for an agent; `default` id uses i18n, others use API `name` (fallback: id). */
export function getAgentDisplayName(
  agent: Pick<AgentSummary, "id" | "name">,
  t: TFunction,
): string {
  // For default agent, preserve i18n unless explicitly customized
  if (agent.id === DEFAULT_AGENT_ID) {
    // If name is customized (not a built-in default placeholder), show custom name
    if (agent.name && !LEGACY_DEFAULT_PLACEHOLDERS.has(agent.name.trim())) {
      return agent.name;
    }
    // Otherwise, fall back to localized default name ("Dr.Claw")
    return t("agent.defaultDisplayName", "Dr.Claw");
  }
  // For other agents, use user-defined name or fallback to id
  return agent.name || agent.id;
}
