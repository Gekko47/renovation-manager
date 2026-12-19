export const RAW_COLOR_PATTERN: RegExp;
export const DEFAULT_ALLOWLIST: string[];
export function checkUiTokens(
  rootDir: string,
  options?: { allowlist?: string[] },
): {
  scanned: number;
  allowlistedFiles: number;
  violations: Array<{ file: string; line: number; token: string }>;
};
