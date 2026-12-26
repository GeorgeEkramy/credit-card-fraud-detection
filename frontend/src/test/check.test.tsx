import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import CheckPage from "../check/CheckPage";
import { analyse, type Model } from "../check/engine";
import { exampleStatement } from "../check/example";
import data from "../check/model.json";
import { guessOptions, parseAmount, parseCsv, parseDate, toPayments } from "../check/parse";
import { forgetStatement } from "../check/kept";
import { shops } from "../check/saved";
import { byMerchant, byMonth, largest, recurring } from "../check/totals";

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

const example = () => {
  const statement = parseCsv(exampleStatement());
  return toPayments(statement, guessOptions(statement)).payments;
};

describe("what a statement adds up to", () => {
  it("finds the subscription and the rent, dearest first, at their latest price", () => {
    expect(recurring(example()).map((r) => [r.merchant, r.every, r.amount])).toEqual([
      ["Northside Rent", "month", 420],
      ["StreamBox Subscription", "month", 14.99],
    ]);
  });

  it("adds up by merchant and by month without losing money", () => {
    const payments = example();
    const spent = payments.reduce((sum, p) => sum + p.amount, 0);
    const top = largest(payments);
    expect(top).toHaveLength(3);
    expect(top[0]!.amount).toBe(Math.max(...payments.map((p) => p.amount)));
    expect(byMerchant(payments)).toHaveLength(7); // six shops and everything else
    expect(byMerchant(payments).reduce((sum, t) => sum + t.amount, 0)).toBeCloseTo(spent);
    expect(byMonth(payments).map((t) => t.label)).toEqual(["2026-09", "2026-10", "2026-11"]);
    expect(byMonth(payments).reduce((sum, t) => sum + t.amount, 0)).toBeCloseTo(spent);
  });
});

describe("acting on a charge", () => {
  const start = async () => {
    forgetStatement();
    localStorage.clear();
    render(<CheckPage />);
    await userEvent.click(screen.getByRole("button", { name: /try an example/i }));
  };

  it("writes the letter for charges that are not yours, and remembers the shop", async () => {
    await start();
    expect(screen.queryByRole("textbox", { name: "Letter to your bank" })).toBeNull();
    await userEvent.click(screen.getAllByRole("button", { name: "Not mine" })[0]!);
    const letter = screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Letter to your bank" });
    expect(letter.value).toContain("I did not make");
    expect(letter.value).toMatch(/2026-\d\d-\d\d · .+ · [\d.,]+/);
    expect(shops("reportedShops").size).toBe(1);
  });

  it("stops warning about a shop you choose to trust", async () => {
    await start();
    await userEvent.click(screen.getAllByRole("button", { name: "I recognise this" })[0]!);
    await userEvent.click(screen.getByRole("button", { name: "Always trust this shop" }));
    expect(shops("trustedShops").size).toBe(1);
    expect(screen.getByRole("button", { name: "Stop trusting this shop" })).toBeInTheDocument();
  });

  it("checks rows pasted from a spreadsheet", async () => {
    forgetStatement();
    render(<CheckPage />);
    const box = screen.getByLabelText("Copy the rows together with the header line, then paste them here.");
    await userEvent.click(box);
    await userEvent.paste("Date\tDescription\tAmount\n03/01/2026\tBakery\t-4.50\n05/01/2026\tBakery\t-4.80");
    await userEvent.click(screen.getByRole("button", { name: "Check these rows" }));
    expect(screen.getByText("Payments checked").nextElementSibling).toHaveTextContent("2");
  });
});
