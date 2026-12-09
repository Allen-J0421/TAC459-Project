import type { ActionType, CaseView, Health, LawFull, LawSummary, Profile, ProfileDetails, Restart, SampleCatalog, Severity, Stats } from "./types";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch {
      /* non-JSON error body */
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

const qs = (params: Record<string, string | null | undefined>) => {
  const entries = Object.entries(params).filter(([, v]) => v) as [string, string][];
  return entries.length ? `?${new URLSearchParams(entries)}` : "";
};

export const api = {
  health: () => req<Health>("/api/health"),
  samples: () => req<SampleCatalog>("/api/samples"),
  sampleVideoUrl: (id: string, view: number) => `/api/samples/${encodeURIComponent(id)}/video/${view}`,
  startSample: (id: string, mode: "review" | "training", profileId: string, requestId: string) =>
    req<{ id: string }>(`/api/samples/${encodeURIComponent(id)}/cases`, json({ mode, profile_id: profileId, request_id: requestId })),

  createProfile: (details: ProfileDetails & { password: string }) => req<Profile>("/api/profiles", json(details)),
  loginProfile: (email: string, password: string) => req<Profile>("/api/profiles/login", json({ email, password })),
  guestProfile: () => req<Profile>("/api/profiles/guest", { method: "POST" }),
  updateProfile: (id: string, details: ProfileDetails & { password?: string }) =>
    req<Profile>(`/api/profiles/${id}`, { ...json(details), method: "PUT" }),
  getProfile: (id: string) => req<Profile>(`/api/profiles/${id}`),
  stats: (id: string) => req<Stats>(`/api/profiles/${id}/stats`),

  createCase: (videos: File[], description: string, mode: "review" | "training", profileId?: string | null) => {
    const form = new FormData();
    videos.forEach((video) => form.append("video", video));
    form.append("description", description);
    form.append("mode", mode);
    if (profileId) form.append("profile_id", profileId);
    return req<{ id: string }>("/api/cases", { method: "POST", body: form });
  },
  getCase: (id: string, profileId?: string | null) =>
    req<CaseView>(`/api/cases/${id}${qs({ profile_id: profileId })}`),
  listCases: (params: { mode?: string; profileId?: string | null } = {}) =>
    req<CaseView[]>(`/api/cases${qs({ mode: params.mode, profile_id: params.profileId })}`),
  setAction: (id: string, action: "accept" | "more_review" | "reject", profileId?: string | null) =>
    req<{ referee_action: string }>(`/api/cases/${id}/action${qs({ profile_id: profileId })}`, json({ action })),
  retry: (id: string, profileId?: string | null) => req<{ id: string }>(`/api/cases/${id}/retry${qs({ profile_id: profileId })}`, { method: "POST" }),
  submitAttempt: (
    id: string,
    body: { profile_id: string; severity: Severity; action_type: ActionType; restart: Restart; rationale: string },
  ) => req<CaseView>(`/api/cases/${id}/attempts`, json(body)),

  rules: () => req<{ grounded: boolean; laws: LawSummary[] }>("/api/rules"),
  rule: (lawId: string) => req<LawFull>(`/api/rules/${lawId}`),

  videoUrl: (id: string, view: number, profileId?: string | null) => `/api/cases/${id}/video/${view}${qs({ profile_id: profileId })}`,
};
