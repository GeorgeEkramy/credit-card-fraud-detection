/** A made-up three-month statement with a few things worth finding in it. */

const EVERYDAY: [merchant: string, typical: number, perMonth: number][] = [
  ["Corner Grocery", 38, 9],
  ["Metro Station", 6, 8],
  ["Cafe Aroma", 7, 7],
  ["City Fuel", 45, 3],
  ["Green Pharmacy", 22, 2],
  ["Book House", 26, 1],
];

export function exampleStatement(): string {
  let seed = 7;
  const random = () => (seed = (seed * 48_271) % 2_147_483_647) / 2_147_483_647;
  const rows: [string, string, number][] = [];
  const add = (date: string, merchant: string, amount: number) => rows.push([date, merchant, amount]);
  const two = (n: number) => String(n).padStart(2, "0");

  for (const month of [9, 10, 11]) {
    for (const [merchant, typical, count] of EVERYDAY) {
      for (let i = 0; i < count; i++) {
        const when = `2026-${two(month)}-${two(1 + Math.floor(random() * 28))} ${two(8 + Math.floor(random() * 13))}:${two(Math.floor(random() * 60))}`;
        add(when, merchant, typical * (0.7 + 0.6 * random()));
      }
    }
    add(`2026-${two(month)}-03 09:00`, "StreamBox Subscription", month === 11 ? 14.99 : 9.99);
    add(`2026-${two(month)}-01 10:00`, "Northside Rent", 420);
    add(`2026-${two(month)}-01 08:00`, "Salary Northwind Ltd", -1650); // money coming in
  }
  add("2026-10-17 13:05", "Cafe Aroma", 8.4);
  add("2026-10-17 13:06", "Cafe Aroma", 8.4);
  add("2026-11-21 03:12", "WEBPAY VERIFY 88213", 0.9);
  add("2026-11-21 03:31", "GadgetPlanet Online", 612);
  add("2026-11-21 03:44", "Prime Electronics Outlet", 548.5);

  rows.sort((a, b) => b[0].localeCompare(a[0])); // newest first, as banks list them
  // amounts above are money spent, which a statement shows as negative
  return ["Date,Description,Amount", ...rows.map(([date, merchant, amount]) => `${date},${merchant},${(-amount).toFixed(2)}`)].join("\n");
}
