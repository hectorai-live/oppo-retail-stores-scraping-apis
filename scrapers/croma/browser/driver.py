"""
Starting and stopping Chrome.

Both functions are "never raises" by design: make_driver() returns None after
explaining why, and close_driver() swallows everything so no chrome.exe is ever
left running.
"""

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import SessionNotCreatedException, WebDriverException

from config.settings import HEADLESS
from src.utils.console import log


def make_driver():
    """Start Chrome. Returns None (after explaining why) if it cannot start."""
    options = Options()
    if HEADLESS:
        # "new" headless renders the same DOM a visible Chrome does; the old
        # mode did not, which is why headless used to come back empty.
        options.add_argument("--headless=new")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    # Headless Chrome otherwise reports no languages, a cheap bot tell.
    options.add_argument("--lang=en-US,en")
    options.add_argument("--disable-notifications")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )

    try:
        driver = webdriver.Chrome(options=options)
    except SessionNotCreatedException as exc:
        log("  Chrome started but Selenium could not create a session.")
        log("  Usual cause: your Chrome and chromedriver versions do not match.")
        log("  Fix: update Google Chrome, then `pip install -U selenium`.")
        log(f"  Details: {str(exc).splitlines()[0]}")
        return None
    except WebDriverException as exc:
        log("  Could not start Google Chrome.")
        log("  Fix: install Chrome from https://www.google.com/chrome/ and retry.")
        log("  If Chrome IS installed, check your internet connection - Selenium")
        log("  downloads the matching driver on first run.")
        log(f"  Details: {str(exc).splitlines()[0]}")
        return None
    except Exception as exc:
        log(f"  Unexpected error starting Chrome [{type(exc).__name__}]: {exc}")
        return None

    # Hide the tells sites use to spot automation: the webdriver flag, and the
    # empty navigator.languages that headless Chrome reports.
    try:
        driver.execute_cdp_cmd(
            "Page.addScriptToEvaluateOnNewDocument",
            {"source":
                "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"
                "Object.defineProperty(navigator,'languages',{get:()=>['en-US','en']});"},
        )
    except Exception:
        pass

    log(f"  Chrome started ({'headless' if HEADLESS else 'visible'}).")
    return driver


def close_driver(driver):
    """Always-safe browser shutdown, so no chrome.exe is left running."""
    if driver is None:
        return
    try:
        driver.quit()
    except Exception:
        pass
