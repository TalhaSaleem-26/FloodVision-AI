export const uuidPattern = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
export const workspaceRoute = new RegExp("^#/app/(" + uuidPattern + ")(?:/(members|dashboard|studio|explorer|analytics|batches|research|reports|activity|temporal|copilot)(?:(?<=studio|explorer|batches|reports)/(" + uuidPattern + "))?)?$", "i");
export const safeReturn = (value: string) =>
  value === "#/app" || value === "#/app/samples" || value === "#/app/settings" || workspaceRoute.test(value) ? value : "#/app";

export function navigate(hash: string, replace = false) {
  if (location.hash === hash) return;
  if (replace) {
    history.replaceState(null, "", hash);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  } else location.hash = hash;
}
