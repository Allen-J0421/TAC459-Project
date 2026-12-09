import { useSyncExternalStore } from "react";
import { api } from "./api";
import type { Profile, ProfileDetails } from "./types";

const KEY = "refai.profile";

function readStored(): Profile | null {
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as Profile) : null;
  } catch {
    return null;
  }
}

function writeStored(p: Profile | null) {
  try {
    if (p) localStorage.setItem(KEY, JSON.stringify(p));
    else localStorage.removeItem(KEY);
  } catch {
    /* storage blocked (private mode) — profile lasts for this page view only */
  }
}

// One active profile across the sidebar, uploads, history and training.
let current = readStored();
const listeners = new Set<() => void>();
const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
};
const snapshot = () => current;
function remember(profile: Profile | null) {
  current = profile;
  writeStored(profile);
  listeners.forEach((listener) => listener());
  return profile;
}

async function signUp(details: ProfileDetails & { password: string }) {
  return remember(await api.createProfile(details));
}
async function signIn(email: string, password: string) {
  return remember(await api.loginProfile(email, password));
}
async function continueAsGuest() {
  return remember(await api.guestProfile());
}
async function saveProfile(details: ProfileDetails & { password?: string }) {
  if (!current) return;
  return remember(await api.updateProfile(current.id, details));
}
async function refreshProfile() {
  const id = current?.id;
  if (!id) return;
  const profile = await api.getProfile(id);
  if (current?.id === id) remember(profile);
}
const signOut = () => { remember(null); };

/** Prototype email/password sign-in; the active profile is remembered on this device. */
export function useProfile() {
  const profile = useSyncExternalStore(subscribe, snapshot);
  return { profile, signUp, signIn, continueAsGuest, saveProfile, signOut, refreshProfile };
}

export const fmtTime = (s: number | null | undefined) => {
  if (s == null || Number.isNaN(s)) return "–";
  const m = Math.floor(s / 60);
  const sec = Math.floor(s % 60);
  return `${m}:${sec.toString().padStart(2, "0")}`;
};

/** "3 min ago" style timestamps; falls back to a short date after a week. */
export const fmtWhen = (iso: string) => {
  const d = new Date(iso);
  const s = (Date.now() - d.getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  if (s < 7 * 86400) return `${Math.floor(s / 86400)} d ago`;
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
};

/** Rule snippets come from Markdown; drop the "_Source: …_" provenance line and inline Markdown markers for previews. */
export const cleanSnippet = (text: string) =>
  text
    .replace(/^_Source:[^_]*_\s*/i, "")
    .replace(/[*_`]+/g, "")
    .replace(/\s+-\s+/g, " · ")
    .trim();
