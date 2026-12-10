// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import CaseResult from "./CaseResult";
import { api } from "../lib/api";
import type { CaseView } from "../lib/types";

vi.mock("../lib/profile", async (original) => ({
  ...await original<typeof import("../lib/profile")>(),
  useProfile: () => ({ profile: { id: "owner" } }),
}));
vi.mock("../lib/theme", () => ({ useSuit: () => undefined }));
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it("keeps a failed sample retry actionable and displays request errors with its owner", async () => {
  const failed: CaseView = {
    id: "sample-run", sample_id: "action_0", sample_title: "Sample incident 01",
    mode: "review", source: "mvfoul", status: "error", stage: "perception",
    description: "", created_at: "2026-12-09T00:00:00Z",
    views: 3, revealed: true, has_expert_label: false, error: "Analysis unavailable",
    referee_action: null, rules_grounded: true, incident_timestamp_s: null,
  };
  vi.spyOn(api, "getCase").mockResolvedValue(failed);
  let rejectRetry: (e: Error) => void = () => undefined;
  vi.spyOn(api, "retry").mockImplementation(() => new Promise((_, reject) => { rejectRetry = reject; }));
  render(<MemoryRouter initialEntries={["/case/sample-run"]}><Routes><Route path="/case/:id" element={<CaseResult />} /></Routes></MemoryRouter>);
  fireEvent.click(await screen.findByRole("button", { name: "Retry" }));
  expect(api.retry).toHaveBeenCalledWith("sample-run", "owner");
  expect((screen.getByRole("button", { name: "Retrying…" }) as HTMLButtonElement).disabled).toBe(true);
  rejectRetry(new Error("Connection lost. Try again."));
  await screen.findByText("Connection lost. Try again.");
  expect((screen.getByRole("button", { name: "Retry" }) as HTMLButtonElement).disabled).toBe(false);
});
