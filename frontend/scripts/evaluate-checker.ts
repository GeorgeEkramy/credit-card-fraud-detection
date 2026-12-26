// Used by ml/fraud_ml/statement.py to measure the engine the browser runs.
import { readFileSync, writeFileSync } from "node:fs";

import { analyse } from "../src/check/engine.ts";

type Window = { hasTime: boolean; payments: [time: number, amount: number, merchant: string][] };

const [modelPath, windowsPath, outputPath] = process.argv.slice(2) as [string, string, string];
const model = JSON.parse(readFileSync(modelPath, "utf8"));
const windows: Window[] = JSON.parse(readFileSync(windowsPath, "utf8"));

const output = windows.map(({ hasTime, payments }) => {
  const results = analyse(
    payments.map(([time, amount, merchant]) => ({ time, amount, merchant })),
    hasTime,
    model,
  );
  return { probability: results.map((r) => r.probability), rule: results.map((r) => Number(r.rule)) };
});

writeFileSync(outputPath, JSON.stringify(output));
