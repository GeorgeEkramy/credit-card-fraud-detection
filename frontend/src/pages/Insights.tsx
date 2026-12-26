/** The graphs from the training run: the same files the README shows, so they cannot disagree. */
import { Card, PageHeader } from "../components/ui";
import { msg, t } from "../i18n";
import calibration from "../../../docs/figures/calibration.png";
import correlation from "../../../docs/figures/correlation.png";
import overview from "../../../docs/figures/data-overview.png";
import drift from "../../../docs/figures/drift.png";
import guard from "../../../docs/figures/guard-decisions.png";
import importance from "../../../docs/figures/importance.png";
import inputs from "../../../docs/figures/label-correlation.png";
import leaderboard from "../../../docs/figures/leaderboard.png";
import statement from "../../../docs/figures/statement-curves.png";
import curves from "../../../docs/figures/test-curves.png";
import threshold from "../../../docs/figures/threshold-cost.png";

const FIGURES = [
  [overview, msg("Fraud often uses very small amounts or about 100 euros, and its share peaks in the early hours.")],
  [correlation, msg("Across all transactions the inputs are unrelated, but among frauds many move together.")],
  [inputs, msg("Which inputs rise and which fall as fraud becomes more likely.")],
  [leaderboard, msg("Model families compared on past data: three boosted tree models lead.")],
  [curves, msg("On later transactions never seen in training: 59 of 74 frauds caught, with 51 false alarms.")],
  [threshold, msg("The money lost stays lowest across a wide range of alert thresholds.")],
  [calibration, msg("A predicted probability matches how often such payments really are fraud.")],
  [importance, msg("The inputs that move the score the most.")],
  [drift, msg("Which inputs changed between the training period and the test period.")],
  [statement, msg("The statement checker on simulated data: nearly 90% of fraud found, over 80% of alerts right.")],
  [guard, msg("The real-time guard: the cheapest choice for each amount and probability (simulated data).")],
] as const;

export default function Insights() {
  return (
    <>
      <PageHeader title={t("Insights")} subtitle={t("How the model was built and how well it does")} />
      <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-2">
        {FIGURES.map(([source, caption]) => (
          <Card key={source}>
            <figure>
              {/* The graphs have a white background; open one to zoom in on a small screen. */}
              <a href={source} target="_blank" rel="noopener" className="block rounded-lg bg-white p-2">
                <img src={source} alt={t(caption)} loading="lazy" className="h-auto w-full" />
              </a>
              <figcaption aria-hidden className="mt-3 text-sm">
                {t(caption)}
              </figcaption>
            </figure>
          </Card>
        ))}
      </div>
    </>
  );
}
