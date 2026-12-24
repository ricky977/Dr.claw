// ── URLs ──────────────────────────────────────────────────────────────────

export const PYPI_URL = "https://pypi.org/pypi/qwenpaw/json";

export const GITHUB_URL =
  "https://github.com/ProjectDrClaw/DrClawAgent" as const;

const DOCS_BASE = "https://github.com/ProjectDrClaw/DrClawAgent/tree/main/docs";

// ── Timing ────────────────────────────────────────────────────────────────

export const ONE_HOUR_MS = 60 * 60 * 1000;

// ── URL helpers ───────────────────────────────────────────────────────────

export const getWebsiteLang = (lang: string): string =>
  lang.startsWith("zh") ? "zh" : "en";

export const getDocsUrl = (_lang: string): string => DOCS_BASE;

export const getFaqUrl = (_lang: string): string => DOCS_BASE;

export const getReleaseNotesUrl = (_lang: string): string =>
  `${GITHUB_URL}/releases`;

export const getFeatureDemosUrl = (_lang: string): string => DOCS_BASE;

// ── Version helpers ────────────────────────────────────────────────────────

// Filter out pre-release versions; post-releases are treated as stable.
// PEP 440 pre-release suffixes: aN / bN / rcN (or cN) / devN.
export const isStableVersion = (v: string): boolean =>
  !/(\d)(a|alpha|b|beta|rc|c|dev)\d*/i.test(v);

// Compare two PEP 440 version strings. Returns >0 if a>b, <0 if a<b, 0 if equal.
// .postN releases sort after their base version (e.g. 1.0.0.post1 > 1.0.0).
// Pre-release versions (aN, bN, rcN) sort before their base version.
export const compareVersions = (a: string, b: string): number => {
  const normalise = (v: string): number[] => {
    // Handle .postN suffix
    const postMatch = v.match(/\.post(\d+)$/i);
    const postNum = postMatch ? Number(postMatch[1]) : 0;
    const baseVersion = v.replace(/\.post\d+$/i, "");

    // Handle pre-release suffix (e.g., 1.0.1b1 -> base=1.0.1, preType=b, preNum=1)
    const preMatch = baseVersion.match(/^(.+?)(a|alpha|b|beta|rc|c)(\d*)$/i);
    let coreVersion = baseVersion;
    let preType = 0; // 0 = stable, -3 = alpha, -2 = beta, -1 = rc
    let preNum = 0;
    if (preMatch) {
      coreVersion = preMatch[1];
      const preLabel = preMatch[2].toLowerCase();
      preType =
        preLabel === "a" || preLabel === "alpha"
          ? -3
          : preLabel === "b" || preLabel === "beta"
          ? -2
          : -1; // rc or c
      preNum = preMatch[3] ? Number(preMatch[3]) : 0;
    }

    const parts = coreVersion.split(/[.\-]/).map((seg) => Number(seg) || 0);
    // Append: preType (0 for stable, negative for pre-release), preNum, postNum
    return [...parts, preType, preNum, postNum];
  };

  const aN = normalise(a);
  const bN = normalise(b);
  const len = Math.max(aN.length, bN.length);
  for (let i = 0; i < len; i++) {
    const diff = (aN[i] ?? 0) - (bN[i] ?? 0);
    if (diff !== 0) return diff;
  }
  return 0;
};

// ── Update markdown ───────────────────────────────────────────────────────
// TODO
export const UPDATE_MD: Record<string, string> = {
  zh: `### Dr.Claw 如何更新

要更新 Dr.Claw 到最新版本，请导入新版离线镜像包并重启服务：

\`\`\`
bash load_and_start.sh .
\`\`\`

源码环境升级后可重启服务：\`drclaw app\` 或 \`drclaw hub\`。`,

  ru: `### Как обновить Dr.Claw

Импортируйте новый офлайн-образ Dr.Claw и перезапустите контейнер:

\`\`\`
bash load_and_start.sh .
\`\`\`

После обновления перезапустите сервис: \`drclaw app\`.`,

  en: `### How to update Dr.Claw

Load the latest offline Dr.Claw image bundle and restart the container:

\`\`\`
bash load_and_start.sh .
\`\`\`

After upgrading from source, restart the service with \`drclaw app\` or \`drclaw hub\`.`,
};
