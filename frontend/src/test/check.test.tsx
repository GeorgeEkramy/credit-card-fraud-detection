import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import CheckPage from "../check/CheckPage";
import { analyse, type Model } from "../check/engine";
import { exampleStatement } from "../check/example";
import data from "../check/model.json";
import { guessOptions, parseAmount, parseCsv, parseDate, toPayments } from "../check/parse";

const model = data as unknown as Model;

describe("reading bank files", () => {
  it.each([
    ["1,234.56", 1234.56],
    ["1.234,56", 1234.56],
    ["12,50", 12.5],
    ["-45", -45],
    ["(45.00)", -45],
    ["EGP 2,000", 2000],
    ["45.00 DR", -45],
    ["n/a", null],
  ])("reads the amount %s", (text, expected) => expect(parseAmount(text)).toBe(expected));

  it("reads dates day first or month first, with or without a time", () => {
    expect(parseDate("03/04/2026", true)).toEqual({ time: Date.UTC(2026, 3, 3) / 1000, hasTime: false });
    expect(parseDate("03/04/2026", false)).toEqual({ time: Date.UTC(2026, 2, 4) / 1000, hasTime: false });
    expect(parseDate("2026-04-03 2:05 PM", true)).toEqual({ time: Date.UTC(2026, 3, 3, 14, 5) / 1000, hasTime: true });
    expect(parseDate("3 Apr 2026", true)?.time).toBe(Date.UTC(2026, 3, 3) / 1000);
    expect(parseDate("soon", true)).toBeNull();
  });

  it("lets the country decide what the file leaves open", () => {
    expect(parseAmount("1.234", true)).toBe(1234);
    expect(parseAmount("1,234", true)).toBe(1.234);
    expect(parseAmount("1.234")).toBe(1.234);
    expect(parseAmount("1,234.56", true)).toBe(1234.56);
    const arabic = parseCsv("التاريخ,البيان,المبلغ\n٠٣/٠٤/٢٠٢٦,مقهى,-١٬٢٥٠٫٥٠\n");
    const options = guessOptions(arabic, { day_first: false, decimal_comma: false });
    expect(toPayments(arabic, options).payments.map((p) => [p.day, p.amount])).toEqual([["2026-03-04", 1250.5]]);
  });

  it("handles semicolons, quotes and separate debit and credit columns", () => {
    const statement = parseCsv('Date;Details;Debit;Credit;Balance\n13/02/2026;"Shop; ""A""";20,00;;100\n14/02/2026;Salary;;900,00;1000\n');
    const { payments, skipped } = toPayments(statement, guessOptions(statement));
    expect(payments.map((p) => [p.merchant, p.amount, p.day])).toEqual([['Shop; "A"', 20, "2026-02-13"]]);
    expect(skipped).toBe(1);
  });
});

describe("statement engine", () => {
  it("finds what is planted in the example statement", () => {
    const statement = parseCsv(exampleStatement());
    const { payments, hasTime } = toPayments(statement, guessOptions(statement));
    const found = analyse(payments, hasTime, model).flatMap((result, i) =>
      result.flagged ? [`${payments[i]!.day} ${payments[i]!.merchant}: ${result.reasons.map(({ text, values = {} }) => text.replace(/\{(\w+)\}/g, (_, k) => String(values[k]))).join("; ")}`] : [],
    );
    const has = (...parts: string[]) => found.some((line) => parts.every((part) => line.includes(part)));
    expect(has("2026-10-17 Cafe Aroma", "charged twice")).toBe(true); // a billing check, not the model
    expect(has("2026-11-03 StreamBox", "went up from 9.99 to 14.99")).toBe(true);
    expect(has("2026-11-21 GadgetPlanet")).toBe(true);
    expect(found.length).toBeLessThan(10); // a normal statement is not buried in warnings
  });
});

describe("statement page", () => {
  it("shows findings for the example and lets the user dismiss one", async () => {
    render(<CheckPage />);
    await userEvent.click(screen.getByRole("button", { name: /try an example/i }));
    const dismiss = screen.getAllByRole("button", { name: "I recognise this" });
    await userEvent.click(dismiss[0]!);
    expect(screen.getByText("You recognise it")).toBeInTheDocument();
  });
});
