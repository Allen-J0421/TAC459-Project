// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import App from "./App";
import { api } from "./lib/api";
import { useProfile } from "./lib/profile";
import { useEffect } from "react";

function Reset() { const { signOut } = useProfile(); useEffect(signOut, [signOut]); return null; }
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
