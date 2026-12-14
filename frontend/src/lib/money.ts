/**
 * Display-only decimal-string formatting. No arithmetic: the string is
 * grouped/padded textually; totals always come from the backend.
 */
export function formatDecimalString(value: string | null | undefined, decimals = 2): string {
  if (value === null || value === undefined || value === "") return "—";
  const match = /^(-?)(\d+)(?:\.(\d+))?$/.exec(value.trim());
  if (!match) return value;
  const [, sign, intPart, fracPart = ""] = match;
  const grouped = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const frac = (fracPart + "0".repeat(decimals)).slice(0, decimals);
  return decimals > 0 ? `${sign}${grouped}.${frac}` : `${sign}${grouped}`;
}

export function formatMoney(value: string | null | undefined): string {
  return formatDecimalString(value, 2);
}
