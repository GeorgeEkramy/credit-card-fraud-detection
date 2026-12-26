import { describe, expect, it } from "vitest";
import { exampleStatement } from "../check/example";
import { guessOptions, parseCsv, toLedger, toPayments } from "../check/parse";
import { affordability, features, instalment, type Line, principal } from "../credit/cashflow";
import parity from "../credit/cashflow-parity.json";

const ledger = (csv: string) => {
  const statement = parseCsv(csv);
  return toLedger(statement, guessOptions(statement));
};

describe("affordability from a statement", () => {
  it("builds the same numbers as the training code", () => {
    for (const { lines, instalment, amount, term, features: expected } of parity) {
      const read = lines.map(([day, value, balance]) => ({ time: Date.parse(day as string) / 1000, amount: value as number, balance: balance as number | null }));
      const row = features(read, instalment, amount, term);
      expect(Object.keys(row)).toEqual(Object.keys(expected));
      for (const [name, value] of Object.entries(expected)) expect(row[name]).toBeCloseTo(value as number, 9);
    }
  });

  it("works out instalments both ways", () => {
    expect(instalment({ amount: 1200, months: 12, rate: 0 })).toBe(100);
    const payment = instalment({ amount: 10_000, months: 24, rate: 18 });
    expect(payment).toBeCloseTo(499.24, 2);
    expect(principal(payment, 24, 18)).toBeCloseTo(10_000, 6);
  });

  it("reads money in and out, from one column or two", () => {
    expect(ledger("Date,Description,Amount,Balance\n2026-01-02,Shop,-5,95\n2026-01-03,Pay,100,195\n2026-01-04,Shop,-1,194")).toMatchObject([
      { amount: -5, balance: 95 },
      { amount: 100, balance: 195 },
      { amount: -1, balance: 194 },
    ]);
    expect(ledger("Date,Details,Debit,Credit\n2026-01-02,Shop,5,\n2026-01-03,Pay,,100").map((line) => line.amount)).toEqual([-5, 100]);
  });

  it("says whether a loan fits, and refuses to judge without income", () => {
    const statement = parseCsv(exampleStatement());
    const options = guessOptions(statement);
    const lines = toLedger(statement, options);
    const small = affordability(lines, { amount: 600, months: 12, rate: 20 })!;
    const large = affordability(lines, { amount: 60_000, months: 12, rate: 20 })!;
    expect(small.verdict).toBe("fits");
    expect(large.verdict).toBe("no");
    expect(large.probability).toBeGreaterThan(small.probability);
    // the salary must not turn up as a payment to check
    expect(toPayments(statement, options).payments.some((p) => p.merchant.startsWith("Salary"))).toBe(false);

    const spending: Line[] = lines.filter((line) => line.amount < 0);
    expect(affordability(spending, { amount: 600, months: 12, rate: 20 })).toBeNull();
  });
});
