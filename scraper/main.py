"""
main.py — Decanter wine scraper entry point.

Usage:
    python main.py

Flow:
    1. Open browser — you log in manually
    2. Iterate search listing pages (configurable range)
    3. For each wine URL not yet in the CSV, scrape and save
    4. Progress is saved every BATCH_SIZE records — safe to interrupt and resume

Resume behaviour:
    Already-scraped URLs are loaded from the CSV at startup.
    Re-running the script will skip them and continue from where it left off.
"""

import csv
import logging
import os
import time

from selenium.common.exceptions import InvalidSessionIdException, WebDriverException

from driver import get_driver
from parser import get_wine_links, parse_wine_page

# ── Configuration ────────────────────────────────────────────────────────────

CSV_FILE = "wine_dataset.csv"

# Pages to scrape (search listing pagination). 1 page = ~15 wines.
# 334 pages ≈ 5000 wines
START_PAGE = 1
END_PAGE = 334

# Save to CSV every N records
BATCH_SIZE = 15

# Seconds to wait between individual wine page requests
DELAY_BETWEEN_WINES = 1.5

# Seconds to wait between listing pages
DELAY_BETWEEN_PAGES = 2.0

# CSV columns — must match the existing dataset schema exactly (case-sensitive)
FIELDS = [
    "url", "title", "description", "score",
    "Producer", "Brand", "Vintage", "Wine Type",
    "Colour", "Country", "Region", "Appellation",
    "Sweetness", "Closure", "Alcohol", "Body",
    "Oak", "Grapes",
]

# ── Logging ───────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


# ── CSV helpers ───────────────────────────────────────────────────────────────

def load_existing_urls() -> set[str]:
    """Return the set of URLs already present in the CSV (for deduplication)."""
    if not os.path.exists(CSV_FILE):
        return set()
    with open(CSV_FILE, "r", encoding="utf-8") as f:
        return {row["url"] for row in csv.DictReader(f)}


def save_batch(batch: list[dict]) -> None:
    """Append a batch of records to the CSV. Creates the file with header if needed."""
    if not batch:
        return
    file_exists = os.path.exists(CSV_FILE)
    with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        if not file_exists:
            writer.writeheader()
        writer.writerows(batch)
    logger.info("Saved %d records to %s", len(batch), CSV_FILE)


# ── Main ──────────────────────────────────────────────────────────────────────

def scrape(driver) -> None:
    """Main scraping loop — iterates pages and wines."""
    existing_urls = load_existing_urls()
    logger.info("Already scraped: %d URLs", len(existing_urls))

    batch: list[dict] = []
    total_saved = 0

    for page in range(START_PAGE, END_PAGE + 1):
        logger.info("── Page %d / %d ──", page, END_PAGE)

        links = get_wine_links(driver, page)
        logger.info("Found %d links on page %d", len(links), page)

        for url in links:
            if url in existing_urls:
                logger.debug("Skip (already scraped): %s", url)
                continue

            logger.info("Scraping: %s", url)

            try:
                data = parse_wine_page(driver, url)
            except (InvalidSessionIdException, WebDriverException) as e:
                # Browser crashed — surface the error so the caller can restart
                raise e
            except Exception as e:
                logger.error("Parse error for %s: %s", url, e)
                continue

            if data is None:
                continue

            batch.append(data)
            existing_urls.add(url)

            if len(batch) >= BATCH_SIZE:
                save_batch(batch)
                total_saved += len(batch)
                batch = []

            time.sleep(DELAY_BETWEEN_WINES)

        time.sleep(DELAY_BETWEEN_PAGES)

    # Flush remaining records
    if batch:
        save_batch(batch)
        total_saved += len(batch)

    logger.info("Done. Total records saved this run: %d", total_saved)


def main() -> None:
    driver = get_driver()

    try:
        driver.get("https://www.decanter.com")
        input("\n➡️  Log in manually, then press Enter to start scraping...\n")

        while True:
            try:
                scrape(driver)
                break
            except (InvalidSessionIdException, WebDriverException):
                # Browser session died mid-run — restart and re-login
                logger.warning("Browser session lost — restarting...")
                try:
                    driver.quit()
                except Exception:
                    pass
                driver = get_driver()
                driver.get("https://www.decanter.com")
                input("\n➡️  Log in again and press Enter to resume...\n")

    finally:
        driver.quit()


if __name__ == "__main__":
    main()