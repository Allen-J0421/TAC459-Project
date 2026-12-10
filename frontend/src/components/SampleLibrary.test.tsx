// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import SampleLibrary from "./SampleLibrary";
import { api } from "../lib/api";
import type { SampleCatalog } from "../lib/types";

const { navigate } = vi.hoisted(() => ({ navigate: vi.fn() }));
vi.mock("react-router-dom", () => ({ useNavigate: () => navigate }));
const catalog: SampleCatalog = {
  samples: Array.from({ length: 5 }, (_, i) => ({ id: `action_${i}`, title: `Sample incident 0${i + 1}`,
    description: "Different angles of one play.", views: 3, available: true, unavailable_reason: null })),
  source: "https://github.com/SoccerNet/sn-mvfoul", citation: "Held et al., VARS, CVPR 2023.",
};
beforeEach(() => {
  navigate.mockReset();
  vi.spyOn(api, "samples").mockResolvedValue(catalog);
  vi.spyOn(api, "startSample").mockResolvedValue({ id: "personal-case" });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

it.each(["review", "training"] as const)("starts %s over LAN HTTP without crypto.randomUUID", async (mode) => {
  const getRandomValues = crypto.getRandomValues.bind(crypto);
  vi.stubGlobal("crypto", { getRandomValues });
  render(<SampleLibrary mode={mode} profileId="user-a" />);
  fireEvent.click(await screen.findByRole("button", { name: /Sample incident 01/ }));
  fireEvent.click(screen.getByRole("button", { name: mode === "training" ? "Start training with this case" : "Analyze this sample" }));
  await waitFor(() => expect(navigate).toHaveBeenCalledWith("/case/personal-case"));
  const key = vi.mocked(api.startSample).mock.calls[0][3];
  expect(key).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
});

it.each(["review", "training"] as const)("previews without analysis and explicitly starts a personal %s run", async (mode) => {
  render(<SampleLibrary mode={mode} profileId="user-a" />);
  fireEvent.click(await screen.findByRole("button", { name: /Sample incident 01/ }));
  const video = screen.getByLabelText("Sample preview view 1") as HTMLVideoElement;
  expect(video.getAttribute("src")).toBe("/api/samples/action_0/video/0");
  expect(video.controls && video.playsInline).toBe(true);
  fireEvent.click(screen.getByRole("button", { name: "View 3" }));
  expect(screen.getByLabelText("Sample preview view 3").getAttribute("src")).toBe("/api/samples/action_0/video/2");
  expect(api.startSample).not.toHaveBeenCalled();
  if (mode === "training") expect(screen.getByText(/decision stays hidden/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: mode === "training" ? "Start training with this case" : "Analyze this sample" }));
  await waitFor(() => expect(navigate).toHaveBeenCalledWith("/case/personal-case"));
  expect(api.startSample).toHaveBeenCalledTimes(1);
  expect(api.startSample).toHaveBeenCalledWith("action_0", mode, "user-a", expect.any(String));
});

it("disables unavailable assets, preserves the explanatory error and requires a user profile", async () => {
  vi.mocked(api.samples).mockResolvedValue({ ...catalog, samples: [{ ...catalog.samples[0], available: false, unavailable_reason: "Sample video files are missing or damaged." }] });
  render(<SampleLibrary mode="review" />);
  fireEvent.click(await screen.findByRole("button", { name: /Sample incident 01/ }));
  expect(screen.getByRole("alert").textContent).toContain("missing or damaged");
  expect((screen.getByRole("button", { name: "Analyze this sample" }) as HTMLButtonElement).disabled).toBe(true);
  expect(screen.queryByLabelText("Sample preview view 1")).toBeNull();
  expect(api.startSample).not.toHaveBeenCalled();
});

it("prevents duplicate clicks and reuses the idempotency key after a failed start", async () => {
  let reject!: (reason: Error) => void;
  vi.mocked(api.startSample).mockImplementationOnce(() => new Promise((_, fail) => { reject = fail; }));
  render(<SampleLibrary mode="review" profileId="user-a" />);
  fireEvent.click(await screen.findByRole("button", { name: /Sample incident 01/ }));
  const button = screen.getByRole("button", { name: "Analyze this sample" });
  fireEvent.click(button); fireEvent.click(button);
  expect(api.startSample).toHaveBeenCalledTimes(1);
  const key = vi.mocked(api.startSample).mock.calls[0][3];
  await act(async () => reject(new Error("Network error")));
  expect(screen.getByRole("alert").textContent).toContain("Network error");
  fireEvent.click(screen.getByRole("button", { name: "Analyze this sample" }));
  await waitFor(() => expect(navigate).toHaveBeenCalled());
  expect(vi.mocked(api.startSample).mock.calls[1][3]).toBe(key);
});

it("retries a failed catalog load and handles an empty library", async () => {
  vi.mocked(api.samples).mockRejectedValueOnce(new Error("Offline"));
  render(<SampleLibrary mode="review" profileId="user-a" />);
  expect((await screen.findByRole("alert")).textContent).toContain("Offline");
  vi.mocked(api.samples).mockResolvedValue({ ...catalog, samples: [] });
  fireEvent.click(screen.getByRole("button", { name: "Retry sample library" }));
  await screen.findByText("No sample cases are available yet.");
});
