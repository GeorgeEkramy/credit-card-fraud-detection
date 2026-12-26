import { describe, expect, it } from "vitest";
import { analyse, type Model } from "../check/engine";
import data from "../check/model.json";
import parity from "../check/parity.json";

type Window = { hasTime: boolean; payments: [number, number, string][]; probability: number[] };

describe("statement engine", () => {
  it("gives the same probabilities as the training code", () => {
    for (const window of parity as unknown as Window[]) {
      const payments = window.payments.map(([time, amount, merchant]) => ({ time, amount, merchant }));
      analyse(payments, window.hasTime, data as unknown as Model).forEach((result, i) =>
        expect(result.probability).toBeCloseTo(window.probability[i]!, 4),
      );
    }
  });
});
