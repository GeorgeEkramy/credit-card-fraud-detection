import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterAll, describe, expect, it } from "vitest";
import CheckPage from "../check/Standalone";
import { LANGUAGES, setLanguage } from "../i18n";

const sources = import.meta.glob(["../**/*.{ts,tsx}", "!../test/**", "!../i18n/**"], { eager: true, query: "?raw", import: "default" });
const locales = import.meta.glob<Record<string, string>>("../i18n/locales/*.json", { eager: true, import: "default" });
const literal = `("(?:\\\\.|[^"\\\\])*")`;

/** Every literal given to t() or msg(), and the reasons of the statement engine. */
const keys = new Set(
  Object.entries(sources).flatMap(([path, source]) => {
    const call = path.endsWith("engine.ts") ? "\\btext:\\s*" : "(?<![\\w.])(?:t|msg)\\(\\s*";
    return [...(source as string).matchAll(new RegExp(call + literal, "g"))].map((found) => JSON.parse(found[1]!) as string);
  }),
);
const slots = (text: string) => (text.match(/\{\w+\}/g) ?? []).sort();

afterAll(() => setLanguage("en"));

describe("languages", () => {
  it.each(Object.keys(LANGUAGES).filter((code) => code !== "en"))("%s has every string, with the same placeholders", (code) => {
    const words = locales[`../i18n/locales/${code}.json`]!;
    expect(keys.size).toBeGreaterThan(250);
    expect([...keys].filter((key) => !words[key])).toEqual([]);
    expect(Object.keys(words).filter((key) => !keys.has(key))).toEqual([]);
    expect([...keys].filter((key) => String(slots(words[key]!)) !== String(slots(key)))).toEqual([]);
  });

  it("switches the page to Arabic, right to left, and remembers it", async () => {
    render(<CheckPage />);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Language" }), "ar");
    expect(await screen.findByRole("heading", { name: locales["../i18n/locales/ar.json"]!["Find the charges you should look at"]! })).toBeVisible();
    expect(document.documentElement).toHaveAttribute("dir", "rtl");
    expect(localStorage.getItem("language")).toBe("ar");
  });
});
