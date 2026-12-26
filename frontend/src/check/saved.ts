/** Shops the person trusts, or has reported before. Kept on this device only. */
import { recall, remember } from "../lib/storage";
import { merchantKey } from "./engine";

export type ShopList = "trustedShops" | "reportedShops";

export function shops(list: ShopList): ReadonlySet<string> {
  try {
    const saved: unknown = JSON.parse(recall(list) ?? "[]");
    return new Set(Array.isArray(saved) ? saved.filter((s) => typeof s === "string") : []);
  } catch {
    return new Set(); // damaged by hand or by another program: start again
  }
}

export function setShop(list: ShopList, merchant: string, listed: boolean): void {
  const next = new Set(shops(list));
  if (listed) next.add(merchantKey(merchant));
  else next.delete(merchantKey(merchant));
  remember(list, JSON.stringify([...next].slice(-500)));
}

export const listed = (list: ReadonlySet<string>, merchant: string) => list.has(merchantKey(merchant));
