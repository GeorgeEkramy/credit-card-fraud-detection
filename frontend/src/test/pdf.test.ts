import { describe, expect, it } from "vitest";
import { guessOptions, toPayments } from "../check/parse";
import { toTable, type Word } from "../check/table";

const word = (text: string, x: number, y: number): Word => ({ text, x, y, width: text.length * 5 });

// A statement page as a PDF stores it: words at positions, numbers lined up under their headings.
const page = [
  word("Example Bank", 40, 800),
  word("Date", 40, 750), word("Description", 120, 750), word("Debit", 350, 750), word("Credit", 420, 750), word("Balance", 490, 750),
  word("01/02/2025", 40, 730), word("SALARY", 120, 730), word("9,000.00", 415, 730), word("9,500.00", 488, 731),
  word("03/02/2025", 40, 715), word("SUPER", 120, 715), word("MARKET", 148, 715), word("250.00", 352, 715), word("9,250.00", 488, 715),
  word("BRANCH 12 CAIRO", 120, 703),
  word("Total", 120, 680), word("250.00", 352, 680), word("9,000.00", 415, 680),
];

describe("PDF statement", () => {
  it("rebuilds the table, joins wrapped descriptions and leaves totals out", () => {
    const table = toTable([page])!;
    expect(table.header).toEqual(["Date", "Description", "Debit", "Credit", "Balance"]);
    expect(table.rows).toEqual([
      ["01/02/2025", "SALARY", "", "9,000.00", "9,500.00"],
      ["03/02/2025", "SUPER MARKET BRANCH 12 CAIRO", "250.00", "", "9,250.00"],
    ]);
    const { payments } = toPayments(table, guessOptions(table));
    expect(payments).toMatchObject([{ amount: 250, merchant: "SUPER MARKET BRANCH 12 CAIRO" }]);
  });

  it("carries the heading to later pages and says when there is no table", () => {
    const next = [word("05/02/2025", 40, 750), word("PHARMACY", 120, 750), word("90.00", 357, 750)];
    expect(toTable([page, next])!.rows).toHaveLength(3);
    expect(toTable([[word("Dear customer, thank you", 40, 700)]])).toBeNull();
  });
});
