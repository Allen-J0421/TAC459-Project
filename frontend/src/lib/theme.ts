import { useEffect, useState } from "react";
import { safeStorage } from "./useMedia";

/**
 * Light/dark theme that follows the sun in Los Angeles: light (Daylight) between LA sunrise and
 * sunset, dark (Pitch Green) the rest of the time. The user can pin light or dark instead.
 * Sun times are computed locally (no network) with the standard NOAA/SunCalc approximation.
 */

export type ThemePref = "auto" | "light" | "dark";
export type Theme = "light" | "dark";
export type Suit = "tactics" | null;

const LA = { lat: 34.0522, lng: -118.2437, tz: "America/Los_Angeles" };
const KEY = "refai-theme";

// ---- sun position (SunCalc's algorithm, trimmed to sunrise/sunset) ----------------------------
const RAD = Math.PI / 180;
const DAY_MS = 864e5;
const J1970 = 2440588;
const J2000 = 2451545;
const J0 = 0.0009;
const OBLIQUITY = RAD * 23.4397;

const toDays = (ms: number) => ms / DAY_MS - 0.5 + J1970 - J2000;
const fromJulian = (j: number) => new Date((j + 0.5 - J1970) * DAY_MS);

/** Sunrise and sunset (as instants) for the solar day containing `ms` at the given place. */
export function sunTimes(ms: number, lat = LA.lat, lng = LA.lng): { sunrise: Date; sunset: Date } {
  const lw = RAD * -lng;
  const phi = RAD * lat;
  const n = Math.round(toDays(ms) - J0 - lw / (2 * Math.PI));
  const ds = J0 + lw / (2 * Math.PI) + n;
  const M = RAD * (357.5291 + 0.98560028 * ds);
  const C = RAD * (1.9148 * Math.sin(M) + 0.02 * Math.sin(2 * M) + 0.0003 * Math.sin(3 * M));
  const L = M + C + RAD * 102.9372 + Math.PI;
  const dec = Math.asin(Math.sin(OBLIQUITY) * Math.sin(L));
  const transit = (a: number) => J2000 + a + 0.0053 * Math.sin(M) - 0.0069 * Math.sin(2 * L);
  const h0 = RAD * -0.833; // sun's upper limb on the horizon, with refraction
  const w = Math.acos((Math.sin(h0) - Math.sin(phi) * Math.sin(dec)) / (Math.cos(phi) * Math.cos(dec)));
  const jNoon = transit(ds);
  const jSet = transit(J0 + (w + lw) / (2 * Math.PI) + n);
  return { sunrise: fromJulian(jNoon - (jSet - jNoon)), sunset: fromJulian(jSet) };
}

/** Noon (approx.) in LA on the LA calendar day `offset` days from the one containing `ms`. */
function laNoon(ms: number, offset = 0): number {
  const parts = new Intl.DateTimeFormat("en-US", { timeZone: LA.tz, year: "numeric", month: "numeric", day: "numeric" })
    .formatToParts(new Date(ms))
    .reduce<Record<string, number>>((acc, p) => (p.type === "literal" ? acc : { ...acc, [p.type]: Number(p.value) }), {});
  return Date.UTC(parts.year, parts.month - 1, parts.day + offset, 20); // 20:00 UTC ≈ noon Pacific
}

/** Which theme the sun says right now in LA, and when that changes next. */
export function solarTheme(now = Date.now()): { theme: Theme; next: Date } {
  const today = sunTimes(laNoon(now));
  if (now < today.sunrise.getTime()) return { theme: "dark", next: today.sunrise };
  if (now < today.sunset.getTime()) return { theme: "light", next: today.sunset };
  return { theme: "dark", next: sunTimes(laNoon(now, 1)).sunrise };
}

export const fmtLATime = (d: Date) =>
  d.toLocaleTimeString("en-US", { timeZone: LA.tz, hour: "numeric", minute: "2-digit" });

// ---- applying it --------------------------------------------------------------------------------
export function getPref(): ThemePref {
  const v = safeStorage.getItem(KEY);
  return v === "light" || v === "dark" ? v : "auto";
}

export function resolveTheme(pref: ThemePref, now = Date.now()): Theme {
  return pref === "auto" ? solarTheme(now).theme : pref;
}

export function applyTheme(theme: Theme) {
  const root = document.documentElement;
  root.dataset.theme = theme;
  root.style.colorScheme = theme;
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme === "dark" ? "#06080d" : "#eef1f6");
}

/** Theme preference + the theme in effect; re-evaluates at LA sunrise/sunset and when the tab wakes. */
export function useTheme() {
  const [pref, setPrefState] = useState<ThemePref>(getPref);
  const [now, setNow] = useState(() => Date.now());

  const solar = solarTheme(now);
  const nextMs = solar.next.getTime();
  const theme = pref === "auto" ? solar.theme : pref;

  useEffect(() => applyTheme(theme), [theme]);

  useEffect(() => {
    // Wake at the next sunrise/sunset (capped so sleep or clock changes can't leave us stale).
    const wait = Math.min(Math.max(nextMs - Date.now() + 1000, 1000), 30 * 60 * 1000);
    const t = window.setTimeout(() => setNow(Date.now()), wait);
    const wake = () => document.visibilityState === "visible" && setNow(Date.now());
    document.addEventListener("visibilitychange", wake);
    return () => {
      window.clearTimeout(t);
      document.removeEventListener("visibilitychange", wake);
    };
  }, [nextMs]);

  const setPref = (p: ThemePref) => {
    safeStorage.setItem(KEY, p);
    setPrefState(p);
  };

  return { pref, setPref, theme, next: solar.next, solarTheme: solar.theme };
}

/** Switch the page to the "tactics board" colour suit (Training) while the component is mounted. */
export function useSuit(suit: Suit) {
  useEffect(() => {
    const root = document.documentElement;
    if (suit) root.dataset.suit = suit;
    else delete root.dataset.suit;
    return () => {
      delete root.dataset.suit;
    };
  }, [suit]);
}
