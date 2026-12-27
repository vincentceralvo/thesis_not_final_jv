import { describe, expect, it } from "vitest";
import { presetRange, storeDay } from "@/components/admin/dates";
import { ApiError, query } from "./api";
import { date, dateTime, label, money, safeNext } from "./format";
import { tone } from "./status";
import { authMessage, checkEmail, checkPassword, collect, photoProblem } from "./validation";

describe("dates", () => {
  it("uses the store's day, not the device's", () => {
    expect(storeDay(new Date("2026-03-01T15:59:00Z"))).toBe("2026-03-01");
    expect(storeDay(new Date("2026-03-01T16:00:00Z"))).toBe("2026-03-02"); // midnight in Manila
  });
  it("builds ranges that include both ends", () => {
    const now = new Date("2026-03-05T04:00:00Z");
    expect(presetRange("7", now)).toEqual({ date_from: "2026-02-27", date_to: "2026-03-05" });
    expect(presetRange("month", now)).toEqual({ date_from: "2026-03-01", date_to: "2026-03-05" });
    expect(presetRange("year", now)).toEqual({ date_from: "2026-01-01", date_to: "2026-03-05" });
  });
  it("shows a plain day as that day, and a moment in store time", () => {
    expect(date("2026-03-01")).toBe("Mar 1, 2026");
    expect(date("2026-03-01T18:00:00Z")).toBe("Mar 2, 2026");
    expect(dateTime("2026-03-01T18:00:00Z")).toContain("2:00");
    expect(date(null)).toBe("–");
  });
});

describe("text", () => {
  it("formats money and names", () => {
    expect(money("1300.5")).toBe("₱1,300.50");
    expect(money(null)).toBe("–");
    expect(label("ready_for_pickup")).toBe("Ready for pickup");
    expect(tone("cancelled")).toBe("bad");
    expect(tone("something_new")).toBe("neutral");
  });
});

describe("redirects after sign-in", () => {
  it.each(["https://evil.example", "//evil.example", "/\\evil.example", "javascript:alert(1)", "", null])("refuses %s", (next) => {
    expect(safeNext(next, "/dashboard")).toBe("/dashboard");
  });
  it("keeps pages of this site", () => expect(safeNext("/orders?page=2", "/dashboard")).toBe("/orders?page=2"));
});

describe("validation", () => {
  it("checks emails and passwords", () => {
    expect(checkEmail("ana@example.com")).toBeUndefined();
    expect(checkEmail("ana@")).toBeTruthy();
    expect(checkPassword("short1")).toContain("8");
    expect(checkPassword("onlyletters")).toContain("number");
    expect(checkPassword("goodpass1")).toBeUndefined();
    expect(collect({ a: undefined, b: "Wrong", c: false })).toEqual({ b: "Wrong" });
  });
  it("checks photos before the upload", () => {
    expect(photoProblem({ type: "image/jpeg", size: 1000 })).toBeUndefined();
    expect(photoProblem({ type: "image/heic", size: 1000 })).toContain("JPEG");
    expect(photoProblem({ type: "image/png", size: 11 * 1024 * 1024 })).toContain("10 MB");
  });
  it("explains sign-in errors", () => {
    expect(authMessage({ code: "invalid_credentials", message: "x", status: 400 })).toContain("don't match");
    expect(authMessage({ message: "Failed to fetch" })).toContain("connection");
  });
});

describe("api helpers", () => {
  it("leaves empty filters out of the address", () => {
    expect(query({ search: "", page: 1, colors: [], sort: undefined, name: "a b" })).toBe("?page=1&name=a+b");
    expect(query()).toBe("");
  });
  it("reads field errors", () => {
    const error = new ApiError("Bad", "validation_error", 400, { photo: ["Too dark"], other: { x: 1 } });
    expect(error.field("photo")).toBe("Too dark");
    expect(error.field("other")).toBeUndefined();
    expect(error.field("missing")).toBeUndefined();
  });
});
