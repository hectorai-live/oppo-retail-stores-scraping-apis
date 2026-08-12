"""
The two modal dialogs on a Croma product page.

    scrape_emi_dialog() -> (emi_offers, no_cost_emi_offers)
    scrape_savings()    -> (instant_offers, super_savings)

Both open a dialog, read a table, and close it again. Both return "NA" rather
than raising when a product simply does not have that section.
"""

import time

from selenium.webdriver.common.by import By
from selenium.common.exceptions import NoSuchElementException, WebDriverException

from config.settings import INSTANT_KEYWORDS, PAGE_WAIT
from src.utils.console import log


def scrape_emi_dialog(driver):
    """Open the EMI dialog once and read both the No-Cost-EMI and EMI tabs.
    Returns (emi_offers, no_cost_emi_offers), each a list[dict] or "NA"."""
    emi_offers, no_cost_offers = "NA", "NA"

    try:
        driver.find_element(By.XPATH, "//button[contains(@class,'btn-link')]").click()
        time.sleep(PAGE_WAIT)
    except (NoSuchElementException, WebDriverException):
        # No EMI link on this product - nothing to read.
        return emi_offers, no_cost_offers

    # --- No Cost EMI tab ---
    try:
        driver.find_element(By.XPATH, "//span[text()='No Cost EMI']").click()
        time.sleep(2)
        collected = []
        banks = driver.find_elements(
            By.XPATH,
            "//div[@class='cp-accordian typ-three']//div[contains(@class,'MuiAccordion-root')]",
        )
        for bank in banks:
            try:
                name_el = bank.find_element(
                    By.XPATH, ".//div[contains(@class,'MuiAccordionSummary-content')]"
                )
                bank_name = name_el.text.strip()
                name_el.click()
                time.sleep(2)
                cells = [c.text.strip() for c in bank.find_elements(By.XPATH, ".//td")]
                for i in range(0, len(cells) - 3, 4):
                    collected.append({
                        "bank": bank_name,
                        "no_cost_emi_months": cells[i],
                        "monthly_plan": cells[i + 1],
                        "interest": cells[i + 2],
                        "discount": cells[i + 3],
                    })
            except Exception:
                # One bank row failed (stale element / re-render). Skip it and
                # keep the banks we already read.
                continue
        no_cost_offers = collected if collected else "NA"
    except NoSuchElementException:
        no_cost_offers = "NA"          # this product has no No-Cost-EMI tab
    except Exception as exc:
        log(f"  Note: no-cost-emi section failed [{type(exc).__name__}]")
        no_cost_offers = "NA"

    # --- EMI tab ---
    try:
        driver.find_element(By.XPATH, "//button//span[starts-with(text(),'EMI')]").click()
        time.sleep(2)
        collected = []
        banks = driver.find_elements(
            By.XPATH,
            "//div[@id='emi-main-container']//div[contains(@class,'MuiAccordion-root')]",
        )
        for bank in banks:
            try:
                name_el = bank.find_element(
                    By.XPATH, ".//div[contains(@class,'MuiAccordionSummary-content')]"
                )
                bank_name = name_el.text.strip()
                name_el.click()
                time.sleep(2)
                cells = [c.text.strip() for c in bank.find_elements(By.XPATH, ".//td")]
                for i in range(0, len(cells) - 3, 4):
                    collected.append({
                        "bank": bank_name,
                        "monthly_plan": cells[i],
                        "interest": cells[i + 1],
                        "discount": cells[i + 2],
                        "total_cost": cells[i + 3],
                    })
            except Exception:
                continue
        emi_offers = collected if collected else "NA"
    except NoSuchElementException:
        emi_offers = "NA"
    except Exception as exc:
        log(f"  Note: emi section failed [{type(exc).__name__}]")
        emi_offers = "NA"

    # --- close dialog ---
    try:
        driver.find_element(By.XPATH, "//div[@class='close-btn']").click()
        time.sleep(2)
    except (NoSuchElementException, WebDriverException):
        pass

    return emi_offers, no_cost_offers


def scrape_savings(driver):
    """Open the Super Savings dialog once, read every offer, and split them:
    offers whose text contains an INSTANT_KEYWORDS word -> instant_offers,
    all remaining offers -> super_savings.
    Returns (instant_offers, super_savings), each a list[dict] or "NA"."""
    instant, other = [], []
    try:
        tiles = driver.find_elements(By.XPATH, "//div[@class='bank-offer-product']")
        if not tiles:
            return "NA", "NA"
        tiles[0].click()
        time.sleep(PAGE_WAIT)

        for offer in driver.find_elements(
            By.XPATH,
            "//div[@class='bank-offer-product-dialog']//span[@class='bank-offers-text-pdp']",
        ):
            try:
                driver.execute_script("arguments[0].scrollIntoView();", offer)
                txt = (offer.get_attribute("textContent") or "").strip()
            except WebDriverException:
                continue
            if not txt:
                continue
            entry = {"offer": txt}
            if any(k in txt.lower() for k in INSTANT_KEYWORDS):
                instant.append(entry)
            else:
                other.append(entry)

        try:
            driver.find_element(
                By.XPATH,
                "//div[@class='bank-offer-product-dialog']//div[@class='close-btn']",
            ).click()
            time.sleep(1)
        except (NoSuchElementException, WebDriverException):
            pass
    except Exception as exc:
        log(f"  Note: super-savings section failed [{type(exc).__name__}]")
        return "NA", "NA"

    return (instant if instant else "NA", other if other else "NA")
