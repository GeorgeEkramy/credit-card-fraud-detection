// Used by ml/fraud_ml/messages.py, so that training and measuring run the very code the browser runs.
//   node scripts/score-messages.ts features input.json output.json
//   node scripts/score-messages.ts judge input.json output.json model.json
import { readFileSync, writeFileSync } from "node:fs";

import { grams, judge } from "../src/message/scam.ts";

const [mode, inputPath, outputPath, modelPath] = process.argv.slice(2) as [string, string, string, string?];
const messages: { text: string; fit?: boolean }[] = JSON.parse(readFileSync(inputPath, "utf8"));
const FEWEST = 5; // a piece must occur in this many training messages

function features() {
  const all = messages.map(({ text }) => grams(text));
  const seen = new Map<string, number>();
  all.forEach((found, i) => messages[i]!.fit && found.forEach((gram) => seen.set(gram, (seen.get(gram) ?? 0) + 1)));
  const vocabulary = [...seen].filter(([, count]) => count >= FEWEST).map(([gram]) => gram).sort();
  const position = new Map(vocabulary.map((gram, i) => [gram, i]));
  const rows = all.map((found) => ({ total: found.length, at: found.flatMap((gram) => position.get(gram) ?? []) }));
  return { vocabulary, rows };
}

function verdicts() {
  const model = JSON.parse(readFileSync(modelPath!, "utf8"));
  return messages.map(({ text }) => judge(model, text));
}

const output = mode === "features" ? features() : verdicts();
writeFileSync(outputPath, JSON.stringify(output));
