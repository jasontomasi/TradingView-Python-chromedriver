import time
import csv
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

# -------------------------------------------------------------
# CONFIGURATION
# -------------------------------------------------------------

CSV_FILE = "SHARES_URLS.csv"
LOG_FILE = "LOGS.txt"
# CHROME_PROFILE_PATH = "user_data/TRADINGVIEW"
WAIT_TIME = 5                     # Wait after loading ticker
BROWSER_HEADLESS = True

# Timeframes to cycle — YOU CAN EDIT THIS LIST
# TF_LIST = ["1D", "4H", "1W", "2D"]
TF_LIST = ["4H", "1D", "1W", "1M"]



# -------------------------------------------------------------
# FLASH LOGGING
# -------------------------------------------------------------
def log_flash(message: str):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {message}\n"
    with open(LOG_FILE, "a") as f:
        f.write(line)
    print(line, end="")


# -------------------------------------------------------------
# LOAD URL LIST
# -------------------------------------------------------------
def load_urls(csv_file):
    urls = []
    with open(csv_file, "r") as f:
        reader = csv.reader(f)
        for row in reader:
            if row and row[0].startswith("http"):
                urls.append(row[0])
    return urls



# -------------------------------------------------------------
# CREATE BROWSER
# -------------------------------------------------------------
def create_browser():
    opts = Options()
    # opts.add_argument('--headless')  # faster headless
    opts.add_argument('--no-sandbox')
    opts.add_argument('--user-data-dir=USER_DATA')
    opts.add_argument('--disable-gpu')
    opts.add_argument('--disable-dev-shm-usage')
    opts.add_argument('--window-size=1920,1080')
    opts.add_argument('--disable-blink-features=AutomationControlled')
    opts.add_argument('--remote-debugging-port=9222')
    return webdriver.Chrome(options=opts)



# -------------------------------------------------------------
# SET TRADINGVIEW TIMEFRAME (with verification + retries)
# -------------------------------------------------------------
def set_timeframe(browser, timeframe: str, max_retries=3):
    """
    Attempts to set the timeframe and verifies success.
    Retries automatically if TradingView ignores keystrokes.

    timeframe examples:
        "1D", "4H", "2D", "1W", "1M", "15", "30"
    """

    # Normalize formatting
    timeframe = timeframe.upper().strip()

    # Parse numeric + alpha portion
    num_part  = ''.join(filter(str.isdigit, timeframe))
    char_part = ''.join(filter(str.isalpha, timeframe))

    # Build keyboard sequence TradingView expects
    # Example: "1D" → "1D", "4H" → "4H"
    shortcut = num_part + char_part

    def get_displayed_tf():
        """
        Reads the currently displayed timeframe label from TV UI.
        """
        try:
            # TradingView places timeframe text in a button near top-left.
            # This selector is stable across the last several versions.
            el = browser.find_element(By.CSS_SELECTOR, 'button[data-name="header-toolbar-timeframe"]')
            return el.text.strip().upper()
        except:
            return None

    # Perform up to max_retries attempts
    for attempt in range(1, max_retries + 1):

        try:
            # 1. Re-focus the chart area
            body = browser.find_element(By.TAG_NAME, "body")
            body.click()
            time.sleep(0.15)

            # 2. Send the shortcut with ENTER
            body.send_keys(shortcut + Keys.ENTER)
            time.sleep(3)

            # 3. Verify
            applied = get_displayed_tf()

            if applied == timeframe:
                log_flash(f"Timeframe switched OK: {timeframe} (attempt {attempt})")
                return True
            else:
                log_flash(
                    f"Verification failed: expected {timeframe}, got {applied}. Retrying ({attempt}/{max_retries})"
                )

        except Exception as e:
            log_flash(f"Error on attempt {attempt}: {e}")

        # Retry delay
        time.sleep(0.7)

    # Failed after all retries
    log_flash(f"FAILED: Could not switch timeframe: {timeframe} after {max_retries} attempts")
    return False




def create_temp_alert(browser, webhook_url: str):
    try:
        # Open Alerts dialog
        wait_click(browser, By.CSS_SELECTOR, 'button[data-name="alerts"]')

        # Create new alert
        wait_click(browser, By.XPATH, '//button[.//span[text()="Create alert"]]')

        # Condition dropdown → Any alert() function call
        wait_click(browser, By.XPATH, '//div[contains(@class,"condition")]')
        wait_click(browser, By.XPATH, '//span[text()="Any alert() function call"]')

        # Enable webhook
        webhook_toggle = wait_click(
            browser,
            By.XPATH,
            '//span[text()="Webhook URL"]/ancestor::label'
        )

        webhook_input = browser.find_element(By.XPATH, '//input[@placeholder="Webhook URL"]')
        webhook_input.clear()
        webhook_input.send_keys(webhook_url)

        # Disable popup / sound (important for stability)
        for label in ["Show popup", "Play sound"]:
            try:
                wait_click(browser, By.XPATH, f'//span[text()="{label}"]/ancestor::label')
            except:
                pass

        # Create alert
        wait_click(browser, By.XPATH, '//button[.//span[text()="Create"]]')

        log_flash("Temporary alert created")

    except Exception as e:
        log_flash(f"ERROR creating alert: {e}")
        raise


# -------------------------------------------------------------
# WAIT WINDOW
# -------------------------------------------------------------

def wait_for_alert_window(seconds=20):
    log_flash(f"Waiting {seconds}s for alert trigger")
    time.sleep(seconds)




# -------------------------------------------------------------
# SCRAPE TRADINGVIEW ALERTS
# -------------------------------------------------------------
def scrape_alerts(browser, ticker, timeframe):
    try:
        alert_elements = browser.find_elements(By.CLASS_NAME, "tv-alert-caption")
        for alert in alert_elements:
            msg = alert.text.strip()
            if msg:
                log_flash(f"ALERT DETECTED ({ticker} | {timeframe}): {msg}")
    except:
        log_flash(f"No alerts found for {ticker} @ {timeframe}")



# -------------------------------------------------------------
# MAIN CYCLE
# -------------------------------------------------------------
def run_cycle():
    urls = load_urls(CSV_FILE)
    log_flash(f"Loaded {len(urls)} URLs from {CSV_FILE}")

    browser = create_browser()

    try:
        for url in urls:
            preticker1 = url.split("/")[-1]
            preticker2 = preticker1.replace("?symbol=", "")
            ticker = preticker2.replace("%3A", ":")

            log_flash("==================================================")
            log_flash(f"Symbol: {ticker}")
            log_flash(f"URL: {url}")

            browser.get(url)
            time.sleep(WAIT_TIME)

            # -----------------------------------------------------
            # TIMEFRAME CYCLING
            # -----------------------------------------------------
            for tf in TF_LIST:
                set_timeframe(browser, tf)
                scrape_alerts(browser, ticker, tf)

            log_flash(f"END: {ticker}")
            log_flash("==================================================")

    except Exception as e:
        log_flash(f"CRASH ERROR: {e}")

    finally:
        browser.quit()
        log_flash("Selenium cycle finished: {timestamp}")



def scan_symbol_with_temp_alert(browser, webhook_url, wait_seconds=20):
    create_temp_alert(browser, webhook_url)
    wait_for_alert_window(wait_seconds)
    delete_latest_alert(browser)




# -------------------------------------------------------------
# DELETE OLD ALERTS
# -------------------------------------------------------------
def delete_latest_alert(browser):
    try:
        # Open Alerts panel
        wait_click(browser, By.CSS_SELECTOR, 'button[data-name="alerts"]')

        # Select top alert (most recent)
        alert_row = WebDriverWait(browser, 10).until(
            EC.presence_of_element_located(
                (By.XPATH, '(//div[contains(@class,"alert-item")])[1]')
            )
        )
        alert_row.click()

        # Delete
        wait_click(browser, By.XPATH, '//button[.//span[text()="Delete"]]')

        # Confirm
        wait_click(browser, By.XPATH, '//button[.//span[text()="Delete"]]')

        log_flash("Temporary alert deleted")

    except Exception as e:
        log_flash(f"ERROR deleting alert: {e}")



# -------------------------------------------------------------
# EXECUTE
# -------------------------------------------------------------
if __name__ == "__main__":
    run_cycle()
