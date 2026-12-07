export interface ApiErrorBody {
  code: string;
  message: string;
  request_id: string;
}

export class ApiError extends Error {
  constructor(public status: number, public detail: ApiErrorBody) {
    super(detail.message);
  }
}

// Replace endpoint-specific response types with generated OpenAPI types when integration begins.
export function createApi(base: URL, accessToken: () => string | undefined) {
  return async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const url = new URL(path, base);
    if (url.origin !== base.origin) throw new Error("API requests must target the configured origin.");
    const headers = new Headers(init.headers);
    if (!headers.has("Accept")) headers.set("Accept", "application/json");
    const token = accessToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const response = await fetch(url, { ...init, headers, credentials: "include", redirect: "error" });
    if (!response.ok) {
      const body: unknown = await response.json().catch(() => null);
      if (body && typeof body === "object" && "code" in body && "message" in body && "request_id" in body
          && typeof body.code === "string" && typeof body.message === "string" && typeof body.request_id === "string") {
        throw new ApiError(response.status, { code: body.code, message: body.message, request_id: body.request_id });
      }
      throw new ApiError(response.status, {
        code: "api_error", message: "The service could not complete the request.",
        request_id: response.headers.get("X-Request-ID") ?? "",
      });
    }
    const accept = headers.get("Accept");
    if (accept === "text/event-stream") {
      if (response.headers.get("Content-Type")?.split(";", 1)[0] !== accept) throw new Error("The activity stream is unavailable.");
      return response as T;
    }
    if (accept === "image/png" || accept === "image/tiff" || accept === "application/pdf" || accept === "text/csv") {
      if (response.headers.get("Content-Type")?.split(";", 1)[0] !== accept) throw new Error("The service returned an unexpected format.");
      return await response.blob() as T;
    }
    return (response.status === 204 ? undefined : await response.json()) as T;
  };
}
