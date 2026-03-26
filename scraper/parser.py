"""
parser.py — Decanter wine page scraper.

Two entry points:
  - get_wine_links(driver, page)  : extract wine URLs from a search listing page
  - parse_wine_page(driver, url)  : extract all fields from a single wine page

Both rely on __NEXT_DATA__ JSON embedded in the page HTML — this is more
reliable than DOM scraping because it gives structured data directly from
the server, without depending on CSS class names that change on every deploy.
"""

import json
import logging
import re
import time

from selenium.common.exceptions import NoSuchElementException, TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

logger = logging.getLogger(__name__)

# Search listing URL template
SEARCH_URL = "https://www.decanter.com/wine-reviews/search/page/{page}/"

# Regex: match wine detail URLs that end with a numeric ID
# e.g. /wine-reviews/italy/piedmont/pio-cesare-barolo-2022-107880
WINE_URL_PATTERN = re.compile(r"/wine-reviews/.+-\d+$")


def _extract_next_data(driver) -> dict:
    """
    Parse the __NEXT_DATA__ JSON blob embedded in every Next.js page.
    This is the primary data source — structured, stable, no CSS dependency.

    Returns:
        Parsed JSON as a dict, or empty dict on failure.
    """
    try:
        script = driver.find_element(By.ID, "__NEXT_DATA__")
        return json.loads(script.get_attribute("innerHTML"))
    except (NoSuchElementException, json.JSONDecodeError) as e:
        logger.warning("Failed to extract __NEXT_DATA__: %s", e)
        return {}


def get_wine_links(driver, page: int = 1) -> list[str]:
    """
    Navigate to a search listing page and return all wine detail URLs.

    Instead of scraping anchor tags from the DOM, we read the wine list
    directly from __NEXT_DATA__ — faster and more reliable.

    Falls back to DOM link extraction if __NEXT_DATA__ doesn't contain wines.

    Args:
        driver: Selenium WebDriver instance.
        page:   Listing page number (1-indexed).

    Returns:
        List of absolute wine detail URLs (deduplicated).
    """
    url = SEARCH_URL.format(page=page)
    driver.get(url)

    try:
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.ID, "__NEXT_DATA__"))
        )
    except TimeoutException:
        logger.warning("Timeout waiting for __NEXT_DATA__ on page %d", page)
        return []

    next_data = _extract_next_data(driver)
    wines = next_data.get("props", {}).get("pageProps", {}).get("wines") or \
            next_data.get("props", {}).get("initialReduxState", {}).get("wines", [])

    if wines:
        base = "https://www.decanter.com/wine-reviews"
        links = []
        for w in wines:
            uri = w.get("uri", "")
            # uri already includes /wine-reviews/ prefix in some responses
            if uri.startswith("/wine-reviews/"):
                links.append("https://www.decanter.com" + uri)
            elif uri:
                links.append(base + uri)
        logger.info("Page %d — extracted %d links from __NEXT_DATA__", page, len(links))
        return links

    # Fallback: parse anchor tags from DOM
    logger.info("Page %d — falling back to DOM link extraction", page)
    time.sleep(1)
    elements = driver.find_elements(By.XPATH, "//a[contains(@href, '/wine-reviews/')]")
    links = set()
    for el in elements:
        href = el.get_attribute("href") or ""
        # Strip query params and trailing slash, keep only wine detail pages
        clean = href.split("?")[0].rstrip("/")
        if WINE_URL_PATTERN.search(clean):
            links.add(clean)
    logger.info("Page %d — extracted %d links from DOM", page, len(links))
    return list(links)


def _extract_description(wine: dict) -> str | None:
    """
    Extract tasting notes from the wine object.

    Decanter stores the description in two places depending on subscription state:
      - wine["description"]                          (full text, requires login)
      - wine["tastings"][0]["consolidated_review"]   (same text, alternative path)

    Both fields are present for logged-in subscribers. We try both and return
    the first non-empty value.
    """
    description = wine.get("description")
    if description:
        return description

    tastings = wine.get("tastings") or wine.get("primary_tasting") and [wine["primary_tasting"]]
    if tastings:
        return tastings[0].get("consolidated_review")

    return None


def _extract_score(wine: dict) -> int | None:
    """
    Extract the numeric score (e.g. 93) from the first tasting.
    Returns None if locked or unavailable.
    """
    tastings = wine.get("tastings") or []
    if not tastings:
        pt = wine.get("primary_tasting")
        if pt:
            tastings = [pt]

    if tastings:
        scores = tastings[0].get("scores") or []
        if scores:
            return scores[0].get("score")
        # Some responses expose rounded_score directly on the tasting
        return tastings[0].get("rounded_score")

    return None


def _extract_metadata(wine: dict) -> dict:
    """
    Extract structured wine metadata from the wine object.

    All fields come from __NEXT_DATA__ — no DOM scraping required.
    CSS class names on Decanter change on every frontend deploy, making
    DOM-based metadata extraction fragile.

    Column names match the existing CSV schema exactly (case-sensitive):
      Producer, Brand, Vintage, Wine Type, Colour, Country,
      Region, Appellation, Sweetness, Closure, Alcohol, Body, Oak, Grapes
    """
    grapes = wine.get("grapes") or []
    grape_str = ", ".join(
        f"{g['grape']['name']} {g.get('percentage', '')}%".strip()
        for g in grapes if g.get("grape")
    )

    return {
        "Producer":    (wine.get("producer") or {}).get("name"),
        "Brand":       wine.get("brand_name"),
        "Vintage":     wine.get("vintage"),
        "Wine Type":   (wine.get("type") or {}).get("name"),
        "Colour":      (wine.get("colour") or {}).get("name"),
        "Country":     (wine.get("country") or {}).get("name"),
        "Region":      (wine.get("region") or {}).get("name"),
        "Appellation": (wine.get("appellation") or {}).get("name"),
        "Sweetness":   (wine.get("sweetness") or {}).get("name"),
        "Closure":     (wine.get("closure") or {}).get("name"),
        "Alcohol":     wine.get("alcohol"),
        "Body":        (wine.get("body") or {}).get("name"),
        "Oak":         (wine.get("oak") or {}).get("name"),
        "Grapes":      grape_str or None,
    }


def parse_wine_page(driver, url: str) -> dict | None:
    """
    Navigate to a wine detail page and extract all available data.

    Data flow:
      1. Load the page
      2. Wait for __NEXT_DATA__ to appear
      3. Parse the embedded JSON — this gives us everything in one shot
      4. Return a flat dict ready for CSV export

    Returns:
        Dict with all wine fields, or None if the page failed to load.
    """
    driver.get(url)

    try:
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.ID, "__NEXT_DATA__"))
        )
    except TimeoutException:
        logger.warning("Timeout loading wine page: %s", url)
        return None

    next_data = _extract_next_data(driver)
    wine = next_data.get("props", {}).get("pageProps", {}).get("wine")

    if not wine:
        logger.warning("No wine object found in __NEXT_DATA__ for: %s", url)
        return None

    description = _extract_description(wine)
    score = _extract_score(wine)
    metadata = _extract_metadata(wine)

    # Warn if description is missing — likely not logged in or paywall active
    if not description:
        logger.warning("No description found (possibly locked): %s", url)

    return {
        "url":         url,
        "title":       wine.get("title") or wine.get("long_title"),
        "description": description,
        "score":       score,
        **metadata,
    }