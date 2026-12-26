/**
 * What was loaded stays while the person looks at other pages. In memory only: a reload forgets it.
 * Apart from the page, so that signing out can clear it without loading the checker.
 */
import type { Options, Statement } from "./parse";

export type Loaded = { statement: Statement; options: Options; name: string };

/** What the person said about a flagged charge. */
export type Mark = "mine" | "notMine";
export let kept: { loaded: Loaded | null; marks: ReadonlyMap<number, Mark> } = { loaded: null, marks: new Map() };

export const keep = (next: typeof kept) => {
  kept = next;
};

/** For signing out: the next person at this computer must not see it. */
export const forgetStatement = () => keep({ loaded: null, marks: new Map() });
