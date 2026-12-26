/** A PDF holds words at positions, not a table. This rebuilds the statement's table for the column picker. */
import { parseDate, type Statement } from "./parse";

export type Word = { text: string; x: number; y: number; width: number };
type Cell = { text: string; left: number; right: number };

const SAME_LINE = 3; // points of difference in height
const SPACE = 6; // a wider gap than this starts a new cell
const DATE = /date|تاريخ/i;
const MONEY = /amount|debit|credit|withdraw|deposit|paid|balance|مبلغ|مدين|دائن|سحب|إيداع|رصيد/i;

/** The page's lines from top to bottom, each as its cells from left to right. */
function lines(words: Word[]): Cell[][] {
  const rows: { y: number; words: Word[] }[] = [];
  for (const word of [...words].sort((a, b) => b.y - a.y)) {
    const row = rows.at(-1);
    if (row && row.y - word.y <= SAME_LINE) row.words.push(word);
    else rows.push({ y: word.y, words: [word] });
  }
  return rows.map((row) => {
    const cells: Cell[] = [];
    for (const { text, x, width } of row.words.sort((a, b) => a.x - b.x)) {
      const last = cells.at(-1);
      if (last && x - last.right <= SPACE) {
        last.text += ` ${text}`;
        last.right = x + width;
      } else cells.push({ text, left: x, right: x + width });
    }
    return cells;
  });
}

const isHeader = (cells: Cell[]) => cells.some((c) => DATE.test(c.text)) && cells.some((c) => MONEY.test(c.text) && !DATE.test(c.text));

/** Each cell goes to the column heading it overlaps most, or else the nearest one. */
function place(cells: Cell[], header: Cell[]): string[] {
  const row = header.map(() => "");
  for (const cell of cells) {
    const closeness = header.map((head) => Math.min(cell.right, head.right) - Math.max(cell.left, head.left));
    const column = closeness.indexOf(Math.max(...closeness)); // negative closeness is the size of the gap
    row[column] = `${row[column]} ${cell.text}`.trim();
  }
  return row;
}

/** Null when no line reads like the heading of a list of transactions. */
export function toTable(pages: Word[][]): Statement | null {
  let header: Cell[] | null = null;
  let date = 0;
  const rows: string[][] = [];
  for (const page of pages) {
    let previous: string[] | null = null;
    for (const cells of lines(page)) {
      if (isHeader(cells)) {
        header ??= cells;
        date = header.findIndex((c) => DATE.test(c.text));
        previous = null;
        continue;
      }
      if (!header) continue;
      const row = place(cells, header);
      if (parseDate(row[date]!, true) ?? parseDate(row[date]!, false)) {
        rows.push(row);
        previous = row;
        continue;
      }
      // A description too long for one line runs on to the next: words only, under one heading.
      const filled = row.flatMap((text, i) => (text ? [i] : []));
      const only = filled.length === 1 ? filled[0]! : -1;
      if (previous && only >= 0 && only !== date && !MONEY.test(header[only]!.text) && !/total|إجمالي/i.test(row[only]!)) {
        previous[only] = `${previous[only]} ${row[only]}`.trim();
      }
      previous = null;
    }
  }
  return header && rows.length ? { header: header.map((c) => c.text), rows } : null;
}
