// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import App from "./App";
import { api } from "./lib/api";
import { useProfile } from "./lib/profile";
import { useEffect } from "react";

function Reset() { const { signOut } = useProfile(); useEffect(signOut, [signOut]); return null; }
function ActivateProfile({ guest }: { guest: boolean }) {
  const { profile, signIn, continueAsGuest } = useProfile();
  useEffect(() => { void (guest ? continueAsGuest() : signIn("navigation-test@example.com", "local-test-only")); }, [guest]);
  return profile ? <span>Test profile ready</span> : null;
}
afterEach(() => { cleanup(); vi.restoreAllMocks(); });
it.each(["/share", "/share/"])("opens %s without login and links back to normal onboarding", async (path) => {
  vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);
  vi.spyOn(api, "health").mockResolvedValue({ ok: true, mock: true, model: "mock", api_key_set: false, rules_grounded: true, laws: [], max_views: 4, max_upload_mb: 50, max_total_upload_mb: 100 });
  const reset = render(<Reset />); reset.unmount();
  render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
  await screen.findByRole("heading", { name: "Open RefAI on your phone" });
  const qr = screen.getByLabelText(`QR code for ${window.location.origin}`);
  await vi.waitFor(() => expect(qr.querySelector("svg")).not.toBeNull());
  expect(screen.getByText(/localhost address/)).toBeTruthy();
  expect(qr.getAttribute("aria-label")).not.toMatch(/profile|case\//);
  fireEvent.click(screen.getByRole("link", { name: "Back to RefAI" }));
  await screen.findByRole("heading", { name: /Every angle/ });
});

it.each([
  { path: "/share", guest: false }, { path: "/share/", guest: false },
  { path: "/share", guest: true }, { path: "/share/", guest: true },
])("keeps navigation on $path for guest=$guest and allows switching back to Review", async ({ path, guest }) => {
  vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);
  vi.spyOn(api, "health").mockResolvedValue({ ok: true, mock: true, model: "mock", api_key_set: false, rules_grounded: true, laws: [], max_views: 4, max_upload_mb: 50, max_total_upload_mb: 100 });
  const profile = { id: "nav-user", name: guest ? "Guest" : "Navigation Test", email: "", soccer_level: "", use_case: "", role: "", team: "", bio: "", is_guest: guest, has_password: !guest, created_at: "2026-12-09T00:00:00Z" };
  vi.spyOn(api, "guestProfile").mockResolvedValue(profile);
  vi.spyOn(api, "loginProfile").mockResolvedValue(profile);
  vi.spyOn(api, "getProfile").mockResolvedValue(profile);
  const reset = render(<Reset />); reset.unmount();
  const setup = render(<ActivateProfile guest={guest} />);
  await screen.findByText("Test profile ready"); setup.unmount();
  render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
  await screen.findByRole("heading", { name: "Open RefAI on your phone" });
  const nav = within(screen.getByRole("navigation", { name: "Main" }));
  for (const label of ["Review", "Training", "History", "Rules", "Share"]) {
    expect(nav.getByRole("link", { name: new RegExp(label) })).toBeTruthy();
  }
  expect(nav.getByRole("link", { name: /Share/ }).getAttribute("aria-current")).toBe("page");
  fireEvent.click(nav.getByRole("link", { name: /Review/ }));
  await screen.findByRole("heading", { name: /Review a disputed play/i });
  expect(nav.getByRole("link", { name: /Review/ }).getAttribute("aria-current")).toBe("page");
});
