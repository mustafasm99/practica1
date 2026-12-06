import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { formatAgo, formatNumber } from "./format";

// Expected texts come from Intl too, so the tests pass in any locale.
const relative = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });

describe("formatAgo", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-06T12:00:00Z"));
  });
  afterEach(() => vi.useRealTimers());

  it("reads timestamps without a zone as UTC (SQLite returns them that way)", () => {
    expect(formatAgo("2026-12-06T11:55:00")).toBe(relative.format(-5, "minute"));
    expect(formatAgo("2026-12-06T11:55:00Z")).toBe(relative.format(-5, "minute"));
    expect(formatAgo("2026-12-06T12:55:00+01:00")).toBe(relative.format(-5, "minute"));
  });

  it("uses the largest unit that fits", () => {
    expect(formatAgo("2026-12-06T09:00:00Z")).toBe(relative.format(-3, "hour"));
    expect(formatAgo("2026-12-04T12:00:00Z")).toBe(relative.format(-2, "day"));
    expect(formatAgo("2026-11-15T12:00:00Z")).toBe(relative.format(-3, "week"));
  });

  it("says just now under a minute", () => {
    expect(formatAgo("2026-12-06T11:59:30Z")).toBe("just now");
  });
});

describe("formatNumber", () => {
  it("formats with the reader's locale", () => {
    expect(formatNumber(1234567)).toBe(new Intl.NumberFormat().format(1234567));
  });
});
