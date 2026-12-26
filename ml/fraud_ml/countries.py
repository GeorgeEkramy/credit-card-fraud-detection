"""What differs between countries: currency, what money buys, and how dates and numbers are written.

``to_model_amount`` is all the service needs. ``countries.json`` is generated, never edited by hand:

    python -m fraud_ml.countries PA.NUS.PRVT.PP.json PA.NUS.FCRF.json

The inputs are the World Bank's purchasing power and exchange rate indicators (CC BY 4.0) as returned by
``https://api.worldbank.org/v2/country/all/indicator/<code>?format=json&per_page=400&mrnev=1``.
"""

import json
import sys
from functools import lru_cache
from pathlib import Path

TABLE = Path(__file__).with_name("countries.json")
COPY = Path("frontend/src/data/countries.json")  # the statement checker works offline, so it carries its own
# Currency changes newer than the CLDR data shipped with Babel.
CHANGED_CURRENCY = {"BG": "EUR"}
PPP_SINCE = 2022  # older purchasing power figures are ignored in favour of the exchange rate


@lru_cache
def table() -> dict:
    return json.loads(TABLE.read_text(encoding="utf-8"))


def to_model_amount(amount: float, currency: str, country: str) -> float:
    """The US amount that buys about as much as ``amount`` does for someone living in ``country``."""
    data = table()
    home, rates = data["countries"][country], data["rates"]
    local = home["currencies"][0]
    if currency != local:  # a foreign purchase: first what it costs the cardholder in their own money
        amount = amount / rates[currency] * rates[local]
    return amount / (home["ppp"] or rates[local])


def known(country: str, currency: str) -> bool:
    return country in table()["countries"] and currency in table()["rates"]


def _values(path: Path) -> dict[str, tuple[float, int]]:
    rows = json.loads(path.read_text(encoding="utf-8"))[1]
    return {r["country"]["id"]: (float(r["value"]), int(r["date"])) for r in rows if r["value"]}


def _plausible(price_level: float) -> bool:
    """Outside this range the two figures are for different money: heavy inflation or a new currency."""
    return 0.1 < price_level < 2


def build(ppp_file: Path, rate_file: Path) -> dict:
    from babel import Locale, UnknownLocaleError
    from babel.languages import get_official_languages
    from babel.numbers import get_territory_currencies

    ppp, fx = _values(ppp_file), _values(rate_file)
    fx["US"] = (1.0, fx.get("US", (1.0, 2024))[1])
    countries, rates = {}, {"USD": 1.0}
    for code in sorted(Locale("en").territories):
        if len(code) != 2 or not code.isalpha() or code in {"EU", "EZ", "UN", "QO", "XA", "XB", "ZZ"}:
            continue
        currencies = get_territory_currencies(code, tender=True, non_tender=False)
        currencies = [CHANGED_CURRENCY[code]] if code in CHANGED_CURRENCY else currencies
        if not currencies:
            continue
        locale = None
        for language in [*get_official_languages(code, de_facto=True, regional=True), "en"]:
            try:
                locale = Locale.parse(f"{language}_{code}")
                break
            except (UnknownLocaleError, ValueError):
                continue
        locale = locale or Locale("en", "GB")
        pattern = locale.date_formats["short"].pattern
        symbols = locale.number_symbols.get("latn") or next(iter(locale.number_symbols.values()))
        countries[code] = {
            "currencies": currencies,
            "day_first": pattern.find("d") < pattern.find("M"),
            "decimal_comma": symbols["decimal"] == ",",
        }
        if code in fx and code not in CHANGED_CURRENCY:  # their published rate is still for the old currency
            rates.setdefault(currencies[0], round(fx[code][0], 6))
    # A country whose own currency has no rate cannot be converted, so it is left out.
    countries = {code: c for code, c in countries.items() if c["currencies"][0] in rates}
    for code, country in countries.items():
        country["currencies"] = [c for c in country["currencies"] if c in rates]
        value, year = ppp.get(code, (None, None))
        usable = (
            value is not None and year >= PPP_SINCE and _plausible(value / rates[country["currencies"][0]])
        )
        country["ppp"], country["year"] = (round(value, 6), year) if usable else (None, None)
    return {
        "source": "World Bank PA.NUS.PRVT.PP and PA.NUS.FCRF (CC BY 4.0); Unicode CLDR through Babel",
        "countries": countries,
        "rates": dict(sorted(rates.items())),
    }


def main() -> None:
    data = build(Path(sys.argv[1]), Path(sys.argv[2]))
    text = json.dumps(data, separators=(",", ":")) + "\n"
    for path in (TABLE, COPY):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    print(f"{len(data['countries'])} countries, {len(data['rates'])} currencies")


if __name__ == "__main__":
    main()
