import { configureStore } from "@reduxjs/toolkit";
import { createApi, type BaseQueryFn } from "@reduxjs/toolkit/query/react";
import { setupListeners } from "@reduxjs/toolkit/query";
import { ApiError, type ApiErrorBody } from "../../services/api";
import { createSession, type Models } from "./session";
import type { paths } from "./schema";

export type Workspace = Models["WorkspaceView"];
export type Role = Models["WorkspaceRole"];
export const roles: Role[] = ["viewer", "editor", "owner"];
export const canManage = (role: Role) => role === "owner";
export const canSubmitAnalysis = (role: Role) => role === "editor" || role === "owner";

const base = new URL(import.meta.env.VITE_API_BASE_URL || "/api/v1/", location.origin);
base.pathname = base.pathname.replace(/\/?$/, "/");
export const session = createSession(base, () => store.dispatch(workspaceApi.util.resetApiState()));

export type QueryError = ApiErrorBody & { status: number };
type Call = { path: string; method?: string; body?: unknown };
const baseQuery: BaseQueryFn<Call, unknown, QueryError> = async ({ path, method, body }, { signal, dispatch }) => {
  try {
    return { data: (await session.authorized(path, {
      method, signal, ...(body === undefined ? {} : {
        headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      }),
    })) ?? null };
  } catch (error) {
    if (error instanceof ApiError) {
      if ((error.status === 403 || error.status === 404) && method && method !== "GET") {
        dispatch(workspaceApi.util.invalidateTags(["Workspaces", "Workspace", "Members"]));
      }
      return { error: { status: error.status, ...error.detail } };
    }
    return { error: { status: 0, code: "unavailable", message: "The service is unavailable. Try again.", request_id: "" } };
  }
};

export const workspaceApi = createApi({
  reducerPath: "workspacesApi", baseQuery, tagTypes: ["Workspaces", "Workspace", "Members"], keepUnusedDataFor: 0,
  refetchOnFocus: true, refetchOnReconnect: true, refetchOnMountOrArgChange: true,
  endpoints: (build) => ({
    summary: build.query<Models["Summary"], { id: string; start: string; end: string }>({
      query: ({ id, start, end }) => ({ path: `workspaces/${id}/analysis-summary?` +
        new URLSearchParams({ start, end, include_measurements: "false" }) }),
    }),
    analyses: build.query<Models["AnalysisPage"], { id: string; start: string; end: string; status: string; offset: number }>({
      query: ({ id, start, end, status, offset }) => {
        const query = { workspace_id: id, start, end, offset } satisfies NonNullable<paths["/api/v1/analyses"]["get"]["parameters"]["query"]>;
        const params = new URLSearchParams({ ...query, offset: String(offset) });
        if (status) params.set("status", status);
        return { path: "analyses?" + params };
      },
    }),
    list: build.query<Models["WorkspacePage"], number>({
      query: (offset) => ({ path: "workspaces?limit=25&offset=" + offset }), providesTags: ["Workspaces"],
    }),
    detail: build.query<Workspace, string>({
      query: (id) => ({ path: "workspaces/" + id }), providesTags: (_result, _error, id) => [{ type: "Workspace", id }],
    }),
    create: build.mutation<Workspace, Models["WorkspaceCreate"]>({
      query: (body) => ({ path: "workspaces", method: "POST", body }), invalidatesTags: ["Workspaces"],
    }),
    update: build.mutation<Workspace, { id: string; body: Models["WorkspaceUpdate"] }>({
      query: ({ id, body }) => ({ path: "workspaces/" + id, method: "PATCH", body }),
      invalidatesTags: (_result, _error, { id }) => ["Workspaces", { type: "Workspace", id }],
    }),
    members: build.query<Models["MemberPage"], { id: string; offset: number }>({
      query: ({ id, offset }) => ({ path: `workspaces/${id}/members?limit=25&offset=${offset}` }),
      providesTags: (_result, _error, { id }) => [{ type: "Members", id }],
    }),
    add: build.mutation<Models["MemberView"], { id: string; body: Models["MemberCreate"] }>({
      query: ({ id, body }) => ({ path: `workspaces/${id}/members`, method: "POST", body }),
      invalidatesTags: (_result, _error, { id }) => ["Workspaces", { type: "Workspace", id }, { type: "Members", id }],
    }),
    change: build.mutation<Models["MemberView"] | null, { id: string; user: string; role?: Role }>({
      query: ({ id, user, role }) => ({
        path: `workspaces/${id}/members/${user}`, method: role ? "PATCH" : "DELETE", body: role && { role },
      }),
      invalidatesTags: (_result, _error, { id }) => ["Workspaces", { type: "Workspace", id }, { type: "Members", id }],
    }),
  }),
});
export const store = configureStore({
  reducer: { [workspaceApi.reducerPath]: workspaceApi.reducer },
  middleware: (defaults) => defaults().concat(workspaceApi.middleware),
  devTools: false,
});
setupListeners(store.dispatch);
