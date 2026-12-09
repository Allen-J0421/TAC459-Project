// @vitest-environment jsdom
import { useEffect } from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "./App";
import { api } from "./lib/api";
import { useProfile } from "./lib/profile";
import type { Profile } from "./lib/types";

vi.mock("./components/UploadBox", () => ({
  default: ({ profileId }: { profileId?: string }) => <div data-testid="upload-owner">{profileId}</div>,
}));
const account: Profile = {
  id: "jordan", name: "Jordan Lee", email: "jordan@example.com", soccer_level: "Amateur / club",
  use_case: "Post-game review as a referee", role: "", team: "", bio: "", is_guest: false, has_password: true, created_at: "2026-12-08",
};

function ResetSession() {
  const { signOut } = useProfile();
  useEffect(signOut, [signOut]);
  return null;
}
function mount(path = "/") {
  return render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
}
function change(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

beforeEach(() => {
  vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);
  const reset = render(<ResetSession />);
  reset.unmount();
  vi.spyOn(api, "health").mockResolvedValue({ ok: true, mock: false, model: "test", api_key_set: true, rules_grounded: true, laws: ["L12"], max_views: 4, max_upload_mb: 50, max_total_upload_mb: 100 });
  vi.spyOn(api, "createProfile").mockResolvedValue(account);
  vi.spyOn(api, "getProfile").mockResolvedValue(account);
  vi.spyOn(api, "loginProfile").mockResolvedValue(account);
  vi.spyOn(api, "listCases").mockResolvedValue([]);
  vi.spyOn(api, "stats").mockResolvedValue({ attempts: 0, avg_points: null, avg_rationale_score: null, severity_accuracy: null, action_accuracy: null, by_action_type: [], common_confusions: [], recent: [] });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it("takes a new user from the landing page through signup, profile editing and personal history", async () => {
  const updated = { ...account, name: "Jordan", bio: "Learning to referee" };
  vi.spyOn(api, "updateProfile").mockResolvedValue(updated);
  mount();
  expect(screen.getByRole("heading", { name: /Every angle/ })).toBeTruthy();
  fireEvent.click(screen.getByRole("link", { name: /Get started/ }));
  change("Your name", account.name);
  change("Email", account.email);
  change("Password", "matchday-test");
  change("What level of soccer are you involved in?", account.soccer_level);
  change("How will you use RefAI?", account.use_case);
  fireEvent.click(screen.getByRole("button", { name: "Create account" }));
  await screen.findByRole("heading", { name: "Review a disputed play" });
  expect(api.createProfile).toHaveBeenCalledWith(expect.objectContaining({ name: account.name, email: account.email, soccer_level: account.soccer_level, use_case: account.use_case, password: "matchday-test" }));
  expect(JSON.parse(localStorage.getItem("refai.profile")!)).not.toHaveProperty("password");
  expect(screen.getByTestId("upload-owner").textContent).toBe(account.id);
  fireEvent.click(screen.getAllByRole("link", { name: `Edit profile for ${account.name}` })[0]);
  change("Your name", "Jordan");
  change("About you", "Learning to referee");
  change("New password", "another-matchday");
  fireEvent.click(screen.getByRole("button", { name: /Save changes/ }));
  await screen.findByRole("status");
  expect(screen.getAllByRole("link", { name: "Edit profile for Jordan" })).toHaveLength(2);
  expect(JSON.parse(localStorage.getItem("refai.profile")!).bio).toBe("Learning to referee");
  expect(api.updateProfile).toHaveBeenCalledWith(account.id, expect.objectContaining({ password: "another-matchday" }));
  expect((screen.getByLabelText("New password") as HTMLInputElement).value).toBe("");
  fireEvent.click(screen.getByRole("link", { name: /Case History/ }));
  await screen.findByRole("heading", { name: "Your case history" });
  await waitFor(() => expect(api.listCases).toHaveBeenCalledWith({ profileId: account.id }));
  fireEvent.click(screen.getAllByRole("link", { name: "Edit profile for Jordan" })[0]);
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
  await screen.findByRole("heading", { name: /Every angle/ });
  expect(localStorage.getItem("refai.profile")).toBeNull();
});

it("signs in an existing account by email and password and keeps it on reload", async () => {
  const view = mount("/login");
  change("Email", account.email);
  change("Password", "matchday-test");
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  await screen.findByRole("heading", { name: "Review a disputed play" });
  expect(api.loginProfile).toHaveBeenCalledWith(account.email, "matchday-test");
  view.unmount();
  mount("/history");
  await screen.findByRole("heading", { name: "Your case history" });
  expect(screen.getAllByRole("link", { name: `Edit profile for ${account.name}` })).toHaveLength(2);
  await waitFor(() => expect(api.getProfile).toHaveBeenCalledWith(account.id));
});

it("offers guest access with a limits note and lets guests use training", async () => {
  const guest = { ...account, id: "guest", name: "Guest", email: "", is_guest: true };
  vi.spyOn(api, "guestProfile").mockResolvedValue(guest);
  mount("/signup");
  expect(screen.getByText(/Guest access is limited/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /Continue as a guest/ }));
  await screen.findByRole("heading", { name: "Review a disputed play" });
  expect(screen.getByTestId("upload-owner").textContent).toBe("guest");
  fireEvent.click(screen.getByRole("link", { name: /^Training/ }));
  await screen.findByRole("heading", { name: "Welcome back, Guest" });
  expect(screen.getByTestId("upload-owner").textContent).toBe("guest");
});

it("shows an incorrect-password error and allows another attempt", async () => {
  vi.mocked(api.loginProfile).mockRejectedValueOnce(new Error("Incorrect password. Try again."));
  mount("/login");
  change("Email", account.email);
  change("Password", "wrong");
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect((await screen.findByRole("alert")).textContent).toContain("Incorrect password");
  change("Password", "matchday-test");
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  await screen.findByRole("heading", { name: "Review a disputed play" });
});

it("masks passwords by default and allows showing them", () => {
  mount("/login");
  const input = screen.getByLabelText("Password") as HTMLInputElement;
  expect(input.type).toBe("password");
  fireEvent.click(screen.getByRole("button", { name: "Show password" }));
  expect(input.type).toBe("text");
  fireEvent.click(screen.getByRole("button", { name: "Hide password" }));
  expect(input.type).toBe("password");
});
