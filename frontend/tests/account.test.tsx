// @vitest-environment jsdom
import { fireEvent, render, screen, cleanup } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import Account from "../src/features/account/page";
import { createSession } from "../src/features/account/session";
import { safeReturn } from "../src/features/account/navigation";

const profile = { id: "one", display_name: "Test", email: "test@example.com", platform_role: "user", created_at: "" };
const error = (status: number) => Response.json({ code: "fixture", message: "Fixture error", request_id: "test" }, { status });
const base = new URL("http://example.test/api/v1/");
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

test("validates password confirmation before sending registration", async () => {
  history.replaceState(null, "", "#/register");
  const fetch = vi.fn(async () => error(401));
  vi.stubGlobal("fetch", fetch);
  render(<Account />);
  const password = await screen.findByLabelText("Password", { exact: true });
  fireEvent.change(screen.getByLabelText("Display name"), { target: { value: "Fixture" } });
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "fixture@example.com" } });
  fireEvent.change(password, { target: { value: "a password longer than 15" } });
  fireEvent.change(screen.getByLabelText("Confirm password"), { target: { value: "different" } });
  fireEvent.click(screen.getByRole("button", { name: "Create account" }));
  expect(await screen.findByRole("alert")).toHaveProperty("textContent", "Passwords must match.");
  expect(fetch).toHaveBeenCalledTimes(1);
});

test("rejects external and malformed return paths", () => {
  for (const value of ["https://example.com", "//example.com", "#/app/../about", "#/app?next=//example.com"]) expect(safeReturn(value)).toBe("#/app");
  expect(safeReturn("#/app/settings")).toBe("#/app/settings");
});

test("coalesces concurrent unauthorized reads, retries and preserves forbidden responses", async () => {
  let rotations = 0;
  const reset = vi.fn();
  vi.stubGlobal("fetch", vi.fn(async (url: URL, init: RequestInit) => {
    if (url.pathname.endsWith("/refresh")) return Response.json({ access_token: "t" + ++rotations });
    if (url.pathname.endsWith("/me")) return Response.json(profile);
    if (url.pathname.endsWith("/forbidden")) return error(403);
    return new Headers(init.headers).get("Authorization") === "Bearer t2" ? Response.json({ ok: true }) : error(401);
  }));
  const session = createSession(base, reset);
  await session.restore();
  const results = await Promise.all([session.authorized("workspaces"), session.authorized("other")]);
  expect(results).toEqual([{ ok: true }, { ok: true }]);
  expect(rotations).toBe(2);
  await expect(session.authorized("forbidden")).rejects.toMatchObject({ status: 403 });
  expect(rotations).toBe(2);
  expect(reset).not.toHaveBeenCalled();
});

test("distinguishes rejected refresh from network failure", async () => {
  const session = createSession(base, () => undefined);
  vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("offline"); }));
  await session.restore();
  expect(session.snapshot().phase).toBe("unavailable");
  vi.stubGlobal("fetch", vi.fn(async () => error(401)));
  await session.restore();
  expect(session.snapshot().phase).toBe("anonymous");
});

test("reports an explicit origin configuration rejection", async () => {
  const session = createSession(base, () => undefined);
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({
    code: "origin_rejected", message: "Rejected", request_id: "test",
  }, { status: 403 })));
  await session.restore();
  expect(session.snapshot()).toMatchObject({
    phase: "unavailable", notice: "This website address is not authorized by the account service.",
  });
});

test("logout during refresh rejects the stale credential and reports failed revocation", async () => {
  let finish: (value: Response) => void = () => undefined;
  vi.stubGlobal("fetch", vi.fn((url: URL) => url.pathname.endsWith("/refresh")
    ? new Promise<Response>((resolve) => { finish = resolve; }) : Promise.reject(new TypeError("offline"))));
  const reset = vi.fn();
  const session = createSession(base, reset);
  const pending = session.restore();
  await session.signOut();
  finish(Response.json({ access_token: "stale" }));
  await pending;
  expect(session.snapshot().phase).toBe("anonymous");
  expect(session.snapshot().notice).toMatch(/could not be confirmed/);
  expect(reset).toHaveBeenCalledOnce();
  await expect(session.authorized("workspaces")).rejects.toMatchObject({ status: 401 });
});
