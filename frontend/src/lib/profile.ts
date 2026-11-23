import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import type { Profile } from "./types";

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

/** Name-only trainee profile, remembered on this device. */
export function useProfile() {
  const [profile, setProfile] = useState<Profile | null>(readStored);

  useEffect(() => {
    if (!profile) return;
    api.getProfile(profile.id).catch(() => {
      // server DB was reset; forget the stale id
      writeStored(null);
      setProfile(null);
    });
  }, [profile?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const create = useCallback(async (name: string) => {
    const p = await api.createProfile(name);
    writeStored(p);
    setProfile(p);
    return p;
  }, []);

  const signOut = useCallback(() => {
    writeStored(null);
    setProfile(null);
  }, []);

  return { profile, create, signOut };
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
