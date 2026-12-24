import { withParams } from "../api/client";
import { can, isoDay, pct } from "./format";

describe("format helpers", () => {
  it("checks roles in order", () => {
    expect(can("admin", "manager")).toBe(true);
    expect(can("manager", "manager")).toBe(true);
    expect(can("viewer", "manager")).toBe(false);
    expect(can(undefined, "viewer")).toBe(false);
  });

  it("formats percentages and days", () => {
    expect(pct(0.637)).toBe("64%");
    expect(pct(null)).toBe("-");
    expect(isoDay(new Date(2026, 11, 24, 23, 30))).toBe("2026-12-24");
  });

  it("drops empty query params", () => {
    expect(withParams("/api/incidents", { status: "open", area: "", page: 2, type: undefined })).toBe("/api/incidents?status=open&page=2");
  });
});
