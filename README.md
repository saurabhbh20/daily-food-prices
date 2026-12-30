# Daily food prices in Indian cities

Website: https://saurabhbh20.github.io/daily-food-prices/

Vegetable, egg and chicken prices by city. It shows the government's state average beside what shops and markets charge. You can check a price you were quoted, or look up a past date.

## What updates by itself

Every morning, at about 9:11 am in India, a GitHub job collects egg rates, live-chicken rates, Hyderabad shop prices and Kerala market prices, then updates the website. If a source fails or a price looks wrong, the last good price stays, with its own date.

GitHub sends a "Run failed" email if a report can't be read, if no prices could be read at all, or if a source has failed three runs in a row.

## Add a government report

1. Download the retail report for a date from the [Price Monitoring System](https://fcainfoweb.nic.in/). Any date works.
2. [Upload it to the `reports` folder](https://github.com/saurabhbh20/daily-food-prices/upload/main/reports) and press **Commit changes**.

The website updates in a minute or two.

## Files

- `index.html`: the website
- `data/`: the prices it shows
- `scripts/fetch_rates.py`: collects the daily rates
- `scripts/read_report.py`: reads government reports

Prices belong to the sources listed on the website and are a guide only. This project isn't run by the government or by any of those sources.
