# Quellen der Langzeitdaten

- gold.csv: Monatswerte 1833 bis 1959 nach Timothy Green, ab 1960 Weltbank (Commodity Markets), zusammengestellt von
  github.com/datasets/gold-prices, Public Domain Dedication and License.
- silber.csv: Monatsdurchschnitte 1960 bis 2025 Weltbank (Commodity Markets, CC BY 4.0), ab 2026 AlyawmGold
  (doi.org/10.5281/zenodo.23738959, CC BY 4.0), unverändert übernommen.
- ethereum.csv: Tagesschlusskurse bis August 2017, Coin Metrics Community Data (CC BY-NC 4.0, nur nicht-kommerziell).
- sp500.csv: Monatsdurchschnitte ab 1871 nach Robert Shiller, github.com/datasets/s-and-p-500 (Public Domain Dedication and License).
  Tageswerte der letzten zehn Jahre lädt die App von FRED (S&P Dow Jones Indices, nur nicht-kommerziell).
- oel.csv: Tagespreise WTI (Cushing) ab 1986, U.S. Energy Information Administration, gemeinfrei, github.com/datasets/oil-prices.
  Der 20.04.2020 mit negativem Preis (-36,98 USD) fehlt, weil ihn eine logarithmische Skala nicht darstellen kann.
- altcoins.csv: eigene Berechnung ab 31.12.2016 (= 100). Je Jahr zu gleichen Teilen die zehn größten Altcoins vom 1. Januar
  (ohne Bitcoin, Ethereum, Solana und Stablecoins), Liste in rotation.py. Marktwerte und ältere Kurse: Coin Metrics Community Data
  (CC BY-NC 4.0, nur nicht-kommerziell), sonst Tagesschlusskurse von Binance. LUNA zählt ab dem 13.05.2022 mit null.

## Logos in der Kursleiste (logos.json)

Coins, Nasdaq und Circle: npm-Pakete cryptocurrency-icons (CC0), @web3icons/core (MIT), GitHub-Sammlungen nvstly/icons und trustwallet/assets.
Logos der übrigen Top-100-Coins: lädt der Browser bei Bedarf von CoinGecko (Adressen in coinlist.py). Strive: CoinGecko, Strategy: CoinMarketCap. Gold, Silber, Öl und S&P 500: eigene Symbole. Alle Marken gehören ihren Inhabern und dienen nur der Zuordnung.

## Altcoin-Check

Umsatz: DefiLlama (api.llama.fi, dailyRevenue). Token im Umlauf und Höchstmenge: CoinGecko (kostenloser Zugang, nicht für kommerzielle Nutzung).
