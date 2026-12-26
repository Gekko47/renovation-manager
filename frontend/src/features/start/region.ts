/**
 * Currency guess from the browser's time zone, with no outside lookup. The
 * language is no use here: many people outside the US browse in US English.
 * Unknown zones return undefined, so the server's own default applies.
 */
const EURO_CITIES =
  "Amsterdam Andorra Athens Berlin Bratislava Brussels Busingen Dublin Helsinki Lisbon Ljubljana Luxembourg Madrid Malta Mariehamn Monaco Paris Podgorica Riga Rome San_Marino Sofia Tallinn Vatican Vienna Vilnius Zagreb";

const ZONE_CURRENCY: Record<string, string> = {
  "Europe/London": "GBP",
  "Europe/Belfast": "GBP",
  "Europe/Jersey": "GBP",
  "Europe/Guernsey": "GBP",
  "Europe/Isle_of_Man": "GBP",
  "Europe/Zurich": "CHF",
  "Europe/Vaduz": "CHF",
  "Europe/Stockholm": "SEK",
  "Europe/Oslo": "NOK",
  "Europe/Copenhagen": "DKK",
  "Europe/Warsaw": "PLN",
  "Europe/Prague": "CZK",
  "Europe/Budapest": "HUF",
  "Europe/Bucharest": "RON",
  "Asia/Nicosia": "EUR",
  "Atlantic/Canary": "EUR",
  "Atlantic/Madeira": "EUR",
  "Atlantic/Azores": "EUR",
  "America/New_York": "USD",
  "America/Detroit": "USD",
  "America/Chicago": "USD",
  "America/Denver": "USD",
  "America/Phoenix": "USD",
  "America/Los_Angeles": "USD",
  "America/Anchorage": "USD",
  "Pacific/Honolulu": "USD",
  "America/Toronto": "CAD",
  "America/Vancouver": "CAD",
  "America/Edmonton": "CAD",
  "America/Winnipeg": "CAD",
  "America/Halifax": "CAD",
  "Pacific/Auckland": "NZD",
};

export function currencyForTimeZone(zone: string): string | undefined {
  if (ZONE_CURRENCY[zone]) return ZONE_CURRENCY[zone];
  if (zone.startsWith("Australia/")) return "AUD";
  const [area, city] = zone.split("/");
  if (area === "Europe" && EURO_CITIES.split(" ").includes(city)) return "EUR";
  return undefined;
}

export function browserRegion(): { timezone: string; currency: string } {
  let timezone = "";
  try {
    timezone = Intl.DateTimeFormat().resolvedOptions().timeZone ?? "";
  } catch {
    // Very old browsers: leave both empty and let the server decide.
  }
  return { timezone, currency: currencyForTimeZone(timezone) ?? "" };
}
