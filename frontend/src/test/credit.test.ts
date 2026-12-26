import { describe, expect, it } from "vitest";
import { parseCsv } from "../check/parse";
import { advise, type Card, rowsFromCsv, template, toText, toValue } from "../credit/model";

const card = {
  features: [
    { name: "amount", label: "Amount", kind: "number", choices: [], better: 0, typical: 1000 },
    { name: "used", label: "Used", kind: "percent", choices: [], better: -1, typical: 0.29 },
    { name: "kind", label: "Kind", kind: "choice", choices: ["Corporation", "Individual"], better: 0, typical: 1 },
  ],
} as unknown as Card;

describe("repayment risk", () => {
  it("declines above the break-even risk, approves well below, asks a person in between", () => {
    // profit 10, loss 90: break even at 10%
    expect(advise(0.02, 10, 90).action).toBe("approve");
    expect(advise(0.1, 10, 90).action).toBe("review");
    expect(advise(0.3, 10, 90).action).toBe("decline");
    expect(advise(0.1, 10, 90).expected).toBeCloseTo(0);
  });

  it("types percentages as whole numbers", () => {
    const used = card.features[1]!;
    expect(toText(used, 0.29)).toBe("29");
    expect(toValue(used, "29%")).toBeCloseTo(0.29);
    expect(toValue(used, " ")).toBeNull();
  });

  it("reads the example file back, and choices by name", () => {
    expect(rowsFromCsv(card, parseCsv(template(card)))).toEqual([{ amount: 1000, used: 0.29, kind: 1 }]);
    expect(rowsFromCsv(card, parseCsv("Kind,Used,Amount\nCorporation,,5"))).toEqual([{ amount: 5, used: null, kind: 0 }]);
  });

  it("says which line and column are wrong", () => {
    expect(() => rowsFromCsv(card, parseCsv("amount,used,kind\n5,1,7"))).toThrow(/one of these/);
    expect(() => rowsFromCsv(card, parseCsv("amount,used,kind\nlots,1,0"))).toThrow(/number/);
    expect(() => rowsFromCsv(card, parseCsv("amount,used\n5,1"))).toThrow(/columns/);
  });
});
