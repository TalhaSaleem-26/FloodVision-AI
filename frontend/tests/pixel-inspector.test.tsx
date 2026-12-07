// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { PixelInspector } from "../src/features/explorer/pixel-inspector";
import { session } from "../src/features/account/store";
import { ApiError } from "../src/services/api";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

test("an unavailable layer does not prevent sampling the other layers", async () => {
  const request = vi.spyOn(session, "authorized").mockImplementation(async (path) => {
    if (path.includes("/vv/")) throw new ApiError(503, { code: "unavailable", message: "Temporary", request_id: "test" });
    if (path.includes("/vh/")) return { state: "nodata" };
    if (path.includes("/water_mask/")) return { state: "valid", value: 1 };
    return { state: "outside_coverage" };
  });
  const onDenied = vi.fn();
  render(<PixelInspector id="test" point={[67, 25]} onDenied={onDenied} />);
  await waitFor(() => expect(screen.getByRole("region", { name: "Numeric pixel samples" })).toHaveProperty("ariaBusy", "false"));
  expect(screen.getByText(/Predicted surface water/)).toBeTruthy();
  expect(screen.getByText("Nodata")).toBeTruthy();
  expect(screen.getByText("Outside coverage")).toBeTruthy();
  expect(screen.getByRole("alert")).toBeTruthy();
  expect(request).toHaveBeenCalledTimes(4);
  expect(onDenied).not.toHaveBeenCalled();
});
