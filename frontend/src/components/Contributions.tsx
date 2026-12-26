/** Why a model scored something the way it did. Alone in its file: the public statement page uses it too. */
import { t } from "../i18n";
import type { Contribution } from "../lib/types";
import { cx } from "./ui";

export function Contributions({ items, label, note }: { items: Contribution[]; label?: (feature: string) => string; note?: string }) {
  if (items.length === 0)
    return <p className="text-sm text-ink-soft">{t("In a batch, reasons are worked out for flagged transactions only.")}</p>;
  const largest = Math.max(...items.map((item) => Math.abs(item.value)), 1e-9);
  return (
    <div>
      <h3 className="text-sm font-semibold">{t("Why this score")}</h3>
      <p className="mb-3 text-xs text-ink-soft">
        {note ?? t("Right of the line pushes towards fraud, left towards legitimate. Longer bars matter more. Values are in log-odds, the model's internal score.")}
      </p>
      <ul className="space-y-1.5">
        {items.map(({ feature, value }) => (
          <li key={feature} className={cx("grid items-center gap-2 text-sm", label ? "grid-cols-[minmax(0,1fr)_5rem_3.5rem] sm:grid-cols-[minmax(7rem,14rem)_1fr_3.5rem]" : "grid-cols-[6rem_1fr_3.5rem]")}>
            <span className={label ? "text-xs" : "truncate font-mono text-xs"}>{label ? label(feature) : feature}</span>
            <span aria-hidden dir="ltr" className="relative block h-3">
              <span className="absolute inset-y-0 left-1/2 w-px bg-line" />
              <span
                className="absolute inset-y-0.5 rounded-sm"
                style={{
                  width: `${(Math.abs(value) / largest) * 50}%`,
                  left: value >= 0 ? "50%" : undefined,
                  right: value < 0 ? "50%" : undefined,
                  background: `var(${value >= 0 ? "--series-fraud" : "--series-legit"})`,
                }}
              />
            </span>
            <span className="tabular text-end font-mono text-xs">
              <bdi dir="ltr">
                {value >= 0 ? "+" : ""}
                {value.toFixed(2)}
              </bdi>
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
