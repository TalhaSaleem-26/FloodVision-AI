import { createApi, ApiError } from "../../services/api";
import type { components } from "./schema";

export type Models = components["schemas"];
export type Phase = "initializing" | "anonymous" | "authenticating" | "authenticated" | "refreshing" | "expired" | "unavailable";
type Session = { phase: Phase; user?: Models["UserView"]; notice?: string; generation: number };
export function createSession(base: URL, onReset: () => void) {
  let state: Session = { phase: "initializing", generation: 0 };
  let token: string | undefined;
  let refresh: Promise<void> | undefined;
  let signedOut = false;
  const listeners = new Set<() => void>();
  const channelName = "floodvision-session:" + base.href;
  const channel = typeof BroadcastChannel === "undefined" ? undefined : new BroadcastChannel(channelName);
  const request = createApi(base, () => token);
  const cookie = createApi(base, () => undefined);
  const set = (next: Session) => { state = next; listeners.forEach((listener) => listener()); };
  const clear = (phase: Phase, notice?: string) => {
    token = undefined;
    set({ phase, generation: state.generation + 1, notice });
    onReset();
  };
  const lock = async <T,>(action: () => Promise<T>): Promise<T> =>
    navigator.locks ? navigator.locks.request(channelName, action) : action();
  if (channel) channel.onmessage = ({ data }) => {
    if (data === "logout" || data === "account-changed") {
      signedOut = true;
      clear("anonymous", "The session changed in another tab. Sign in to continue.");
    }
  };
  const browserLogout = async () => {
    await cookie("auth/logout", { method: "POST" });
  };
  const exchange = async (path: string, generation: number, body?: Models["Login"]) => {
    const result = await cookie<Models["AccessToken"]>(path, {
      method: "POST", ...(body && { body: JSON.stringify(body), headers: { "Content-Type": "application/json" } }),
    });
    if (state.generation !== generation) return;
    token = result.access_token;
    const user = await request<Models["UserView"]>("auth/me");
    if (state.generation !== generation) return;
    if (state.user && state.user.id !== user.id) {
      signedOut = true;
      clear("anonymous", "The browser account changed. Sign in to continue.");
      return;
    }
    set({ phase: "authenticated", user, generation });
  };
  const restore = () => {
    if (signedOut) return Promise.resolve();
    if (refresh) return refresh;
    const before = state;
    set({ ...before, phase: before.user ? "refreshing" : "initializing" });
    refresh = lock(async () => {
      if (state.generation !== before.generation) return;
      await exchange("auth/refresh", before.generation);
    }).catch((error: unknown) => {
      if (state.generation !== before.generation) return;
      if (error instanceof ApiError && error.status === 401) clear(before.user ? "expired" : "anonymous");
      else if (error instanceof ApiError && error.detail.code === "origin_rejected") {
        clear("unavailable", "This website address is not authorized by the account service.");
      } else clear("unavailable", "The account service could not be reached. Try again.");
    }).finally(() => { refresh = undefined; });
    return refresh;
  };
  return {
    snapshot: () => state,
    subscribe(listener: () => void) { listeners.add(listener); return () => { listeners.delete(listener); }; },
    restore,
    async signIn(credentials: Models["Login"]) {
      signedOut = false;
      clear("authenticating");
      const { generation } = state;
      try {
        await lock(async () => {
          if (state.generation !== generation) return;
          await exchange("auth/token", generation, credentials);
          if (state.generation === generation) channel?.postMessage("account-changed");
        });
      } catch (error) {
        if (state.generation === generation) clear("anonymous");
        throw error;
      }
    },
    register: (payload: Models["Registration"]) => cookie<Models["UserView"]>("auth/register", {
      method: "POST", body: JSON.stringify(payload), headers: { "Content-Type": "application/json" },
    }),
    async signOut() {
      signedOut = true;
      clear("anonymous");
      const generation = state.generation;
      channel?.postMessage("logout");
      try { await lock(browserLogout); }
      catch {
        if (state.generation === generation) set({ ...state, notice: "Signed out locally. Server revocation could not be confirmed." });
      }
    },
    async authorized<T>(path: string, init?: RequestInit) {
      const generation = state.generation;
      const sent = token;
      const invalid = () => new ApiError(401, { code: "session_changed", message: "Sign in to continue.", request_id: "" });
      try {
        if (!sent) throw invalid();
        const result = await request<T>(path, init);
        if (state.generation !== generation) throw invalid();
        return result;
      } catch (error) {
        if (!(error instanceof ApiError) || error.status !== 401 || state.generation !== generation || !sent) throw error;
        if (token === sent) await restore();
        if (state.generation !== generation || !token || init?.signal?.aborted) throw error;
        try {
          const result = await request<T>(path, init);
          if (state.generation !== generation) throw invalid();
          return result;
        } catch (retryError) {
          if (retryError instanceof ApiError && retryError.status === 401 && state.generation === generation) clear("expired");
          throw retryError;
        }
      }
    },
  };
}
