from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.options import Options


def get_driver():
    """
    Create and return a configured Chrome WebDriver instance.

    webdriver-manager automatically downloads the ChromeDriver version
    that matches the currently installed Chrome browser — no manual
    driver management needed.

    The --disable-blink-features=AutomationControlled argument prevents
    Chrome from exposing the automation flag that sites use to detect bots.
    """
    options = Options()

    # Open browser in full screen for better compatibility with dynamic pages
    options.add_argument("--start-maximized")

    # Hide the automation fingerprint so Decanter doesn't detect Selenium
    options.add_argument("--disable-blink-features=AutomationControlled")

    driver = webdriver.Chrome(
        # Automatically resolves the correct ChromeDriver for the installed Chrome
        service=Service(ChromeDriverManager().install()),
        options=options,
    )

    return driver