// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import UploadBox from "./UploadBox";

const { navigate } = vi.hoisted(() => ({ navigate: vi.fn() }));
vi.mock("react-router-dom", () => ({ useNavigate: () => navigate }));
const health = {
  ok: true, mock: true, model: "mock", api_key_set: false, rules_grounded: true, laws: ["L12"],
  max_views: 4, max_upload_mb: 50, max_total_upload_mb: 100,
};
const clip = (name: string, bytes = 16) => new File([new Uint8Array(bytes)], name, { type: "video/mp4" });

beforeEach(() => {
  navigate.mockReset();
  vi.spyOn(api, "health").mockResolvedValue(health);
  vi.spyOn(api, "createCase").mockResolvedValue({ id: "joint-case" });
  let id = 0;
  vi.stubGlobal("URL", class extends URL {
    static createObjectURL = vi.fn(() => `blob:preview-${id++}`);
    static revokeObjectURL = vi.fn();
  });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

async function mount(mode: "review" | "training" = "review") {
  render(<UploadBox mode={mode} profileId={mode === "training" ? "trainee" : undefined} cta="Submit incident" showDescription={mode === "review"} />);
  const input = screen.getByLabelText("Add camera views") as HTMLInputElement;
  await waitFor(() => expect(input.disabled).toBe(false));
  return input;
}
function select(input: HTMLInputElement, files: File[]) {
  fireEvent.change(input, { target: { files } });
}

describe("multi-view uploads", () => {
  it.each(["review", "training"] as const)("submits all selected views once in %s", async (mode) => {
    const input = await mount(mode);
    expect(input.multiple).toBe(true);
    const files = [clip("a.mp4"), clip("b.mp4"), clip("c.mp4"), clip("d.mp4")];
    select(input, files.slice(0, 2));
    select(input, files.slice(2));
    expect(screen.getAllByLabelText(/Preview view/)).toHaveLength(4);
    expect(screen.getByRole("status").textContent).toContain("4 / 4 views");
    fireEvent.click(screen.getByRole("button", { name: "Submit incident" }));
    await waitFor(() => expect(navigate).toHaveBeenCalledWith("/case/joint-case"));
    expect(api.createCase).toHaveBeenCalledTimes(1);
    expect(api.createCase).toHaveBeenCalledWith(files, "", mode, mode === "training" ? "trainee" : undefined);
  });

  it("adds dropped files and removes just one view without recreating other previews", async () => {
    const input = await mount();
    const files = [clip("a.mp4"), clip("b.mp4"), clip("c.mp4")];
    select(input, files.slice(0, 1));
    fireEvent.drop(input.closest("label")!, { dataTransfer: { files: files.slice(1) } });
    expect(screen.getAllByLabelText(/Preview view/)).toHaveLength(3);
    const first = screen.getByLabelText("Preview view 1").getAttribute("src");
    const removed = screen.getByLabelText("Preview view 2").getAttribute("src");
    fireEvent.click(screen.getByRole("button", { name: "Remove view 2" }));
    expect(screen.getAllByLabelText(/Preview view/)).toHaveLength(2);
    expect(screen.getByLabelText("Preview view 1").getAttribute("src")).toBe(first);
    expect(URL.revokeObjectURL).toHaveBeenCalledWith(removed);
    expect(URL.createObjectURL).toHaveBeenCalledTimes(3);
    fireEvent.click(screen.getByRole("button", { name: "Submit incident" }));
    await waitFor(() => expect(api.createCase).toHaveBeenCalledWith([files[0], files[2]], "", "review", undefined));
    cleanup();
    expect(URL.revokeObjectURL).toHaveBeenCalledTimes(3);
  });

  it("uses the server's explicit two-view limit and rejects an entire overflowing batch", async () => {
    vi.mocked(api.health).mockResolvedValue({ ...health, max_views: 2 });
    const input = await mount();
    select(input, [clip("a.mp4")]);
    select(input, [clip("b.mp4"), clip("c.mp4")]);
    expect(screen.getByRole("alert").textContent).toContain("up to 2 views");
    expect(screen.getAllByLabelText(/Preview view/)).toHaveLength(1);
    expect(screen.getByRole("status").textContent).toContain("1 / 2 views");
  });

  it("rejects invalid type, empty files, per-file and cumulative size overflow without losing selected views", async () => {
    vi.mocked(api.health).mockResolvedValue({ ...health, max_upload_mb: 1, max_total_upload_mb: 1 });
    const input = await mount();
    select(input, [clip("a.mp4", 600_000)]);
    const invalid = [
      new File(["notes"], "notes.txt", { type: "text/plain" }),
      clip("empty.mp4", 0), clip("large.mp4", 1024 * 1024 + 1), clip("total.mp4", 600_000),
    ];
    for (const file of invalid) {
      select(input, [file]);
      expect(screen.getByRole("alert").textContent).toContain("No new files were added");
      expect(screen.getAllByLabelText(/Preview view/)).toHaveLength(1);
    }
  });

  it("keeps files after a failed upload, prevents duplicate submissions and retries", async () => {
    let reject!: (reason: Error) => void;
    vi.mocked(api.createCase).mockImplementationOnce(() => new Promise((_, fail) => { reject = fail; }));
    const input = await mount();
    const file = clip("a.mp4");
    select(input, [file]);
    const submit = screen.getByRole("button", { name: "Submit incident" });
    fireEvent.click(submit);
    fireEvent.click(submit);
    expect(api.createCase).toHaveBeenCalledTimes(1);
    expect(input.disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Remove view 1" }) as HTMLButtonElement).disabled).toBe(true);
    await act(async () => reject(new Error("Network unavailable")));
    expect(screen.getByRole("alert").textContent).toContain("Network unavailable");
    expect(screen.getAllByLabelText(/Preview view/)).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Submit incident" }));
    await waitFor(() => expect(navigate).toHaveBeenCalledWith("/case/joint-case"));
    expect(api.createCase).toHaveBeenCalledTimes(2);
  });

  it("disables uploads until server limits load, and lets the user retry a settings failure", async () => {
    vi.mocked(api.health).mockRejectedValueOnce(new Error("Offline"));
    render(<UploadBox mode="review" cta="Submit incident" />);
    await screen.findByRole("alert");
    const input = screen.getByLabelText("Add camera views") as HTMLInputElement;
    expect(input.disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Retry upload settings" }));
    await waitFor(() => expect(input.disabled).toBe(false));
    expect(screen.getByRole("status").textContent).toContain("0 / 4 views");
  });
});
