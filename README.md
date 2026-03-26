# Decanter Wine Scraper

A Selenium-based scraper for collecting wine reviews from [Decanter](https://www.decanter.com/wine-reviews/). Extracts tasting notes, scores, and structured metadata from authenticated sessions.

## How It Works

Decanter is a Next.js application. Every page embeds a `__NEXT_DATA__` JSON blob in the HTML that contains the full wine object — producer, region, appellation, tasting notes, score, and more. The scraper reads this JSON directly instead of parsing the DOM, which makes it fast and resilient to frontend changes.

**Flow:**
1. Browser opens — you log in manually
2. Scraper iterates search listing pages (`/wine-reviews/search/page/N/`)
3. For each wine URL, it extracts all fields from `__NEXT_DATA__`
4. Records are saved to CSV every 15 wines
5. Progress is persisted — safe to stop and resume at any time

## Output

`wine_dataset.csv` with the following columns:

| Column | Description |
|---|---|
| `url` | Wine page URL |
| `title` | Full wine name |
| `description` | Tasting notes (requires login) |
| `score` | Decanter score (e.g. 93) |
| `Producer` | Producer name |
| `Brand` | Sub-label or cuvée name |
| `Vintage` | Vintage year |
| `Wine Type` | Still / Sparkling / Fortified |
| `Colour` | Red / White / Rosé / Orange |
| `Country` | Country of origin |
| `Region` | Wine region |
| `Appellation` | Appellation or MGA |
| `Sweetness` | Dry / Off-dry / Sweet |
| `Closure` | Cork / Screwcap / etc. |
| `Alcohol` | ABV percentage |
| `Body` | Light / Medium / Full |
| `Oak` | Yes / No |
| `Grapes` | Grape varieties with percentages |

## Requirements

- Python 3.10+
- Google Chrome installed
- Decanter Premium subscription

## Setup

```bash
git clone https://github.com/YOUR_USERNAME/decanter-wine-scraper.git
cd decanter-wine-scraper

python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

pip install -r requirements.txt
```

## Usage

```bash
python scraper/main.py
```

The browser will open. Log in to Decanter manually, then press **Enter** in the terminal to start scraping.

To control how many pages to scrape, edit these constants in `main.py`:

## Project Structure

```
decanter-wine-scraper/
├── scraper/
│   ├── main.py       # Entry point — pagination loop, CSV saving, resume logic
│   ├── parser.py     # Page parsing — __NEXT_DATA__ extraction and field mapping
│   └── driver.py     # Chrome WebDriver setup
├── data/
│   └── wine_dataset.csv   # Output (gitignored)
├── requirements.txt
└── README.md
```

## Notes

- Tasting notes are only available to logged-in Decanter Premium subscribers
- Delays between requests: 1.5s per wine, 2s per listing page
- If the browser session is lost mid-run, the scraper will prompt you to log in again and resume automatically
- Already-scraped URLs are skipped on resume — no duplicates
