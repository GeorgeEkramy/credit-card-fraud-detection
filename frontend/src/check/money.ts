import { locale } from "../i18n";

/** Statement amounts carry no currency: two decimals, written the reader's way. */
export const money = (x: number) => x.toLocaleString(locale(), { minimumFractionDigits: 2, maximumFractionDigits: 2 });
