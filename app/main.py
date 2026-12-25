"""Module providing confirmation for Netflix Household update"""
import imaplib
import email
import re
import time
import os
from selenium import webdriver
from selenium.webdriver import Keys
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException

EMAIL_IMAP = os.environ['EMAIL_IMAP']
EMAIL_LOGIN = os.environ['EMAIL_LOGIN']
EMAIL_PASSWORD = os.environ['EMAIL_PASSWORD']
NETFLIX_EMAIL_SENDER = os.environ['NETFLIX_EMAIL_SENDER']


def extract_links(text):
    """Finds all https links"""
    url_pattern = r'https?://\S+'
    urls = re.findall(url_pattern, text)
    return urls

# Netflix no longer exposes a stable data-uia on this button, so match its label.
# "confirm" covers both "Confirmar actualización" and "Confirm update".
CONFIRM_BUTTON = (
    By.XPATH,
    '//*[@data-uia="set-primary-location-action"]'
    ' | //*[self::button or @role="button"]'
    '[starts-with(translate(normalize-space(.), "CONFIRM", "confirm"), "confirm")]'
)
SUCCESS_HEADINGS = ("actualizaste tu hogar", "updated your netflix household")


def page_headings(driver):
    """Returns the visible headings of the current page"""
    return driver.execute_script(
        "return [...document.querySelectorAll('h1,h2,h3')]"
        ".map(e => e.innerText.trim()).filter(Boolean)"
    )


def page_buttons(driver):
    """Returns label and data-uia of every button on the current page"""
    return driver.execute_script(
        "return [...document.querySelectorAll('button,[role=button]')]"
        ".map(e => `${e.innerText.trim()} [${e.getAttribute('data-uia')}]`)"
    )


def is_updated(driver):
    """Checks whether Netflix shows the household updated page"""
    text = " ".join(page_headings(driver)).lower()
    return any(heading in text for heading in SUCCESS_HEADINGS)


def confirm_household(driver):
    """Clicks the confirm button and waits for Netflix to acknowledge it"""
    try:
        print("Waiting for confirmation button to be clickable...")
        element = WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable(CONFIRM_BUTTON)
        )
        print("Clicking the confirmation button...")
        element.click()
    except TimeoutException:
        print("Error: confirmation button not found.")
    else:
        try:
            WebDriverWait(driver, 20).until(is_updated)
            print("Household update confirmed by Netflix.")
            return True
        except TimeoutException:
            print("Error: clicked, but Netflix did not show the success page.")

    print("Page headings:", page_headings(driver))
    print("Page buttons:", page_buttons(driver))
    return False


def open_link_with_selenium(body):
    """Opens Selenium and clicks a button to confirm connection"""
    print("Extracting links from email body...")
    links = extract_links(body)

    for link in links:
        print(f"Found link: {link}")
        if "update-primary-location" in link:
            print(f"Target confirmation link detected: {link}")
            options = webdriver.ChromeOptions()
            options.add_argument("--headless")

            print("Connecting to remote Selenium server...")
            driver = webdriver.Remote(
                command_executor='http://netflix_watcher_selenium:4444/wd/hub',
                options=options
            )

            try:
                print("Navigating to confirmation link...")
                driver.get(link)
                confirm_household(driver)
            finally:
                print("Closing Selenium browser.")
                driver.quit()
        else:
            print("This link does not match the confirmation URL pattern.")

def fetch_last_unseen_email():
    """Gets body of last unseen mail from inbox"""
    mail = imaplib.IMAP4_SSL(EMAIL_IMAP)
    mail.login(EMAIL_LOGIN, EMAIL_PASSWORD)
    mail.select("inbox")

    _, email_ids = mail.search(None, '(UNSEEN FROM ' + NETFLIX_EMAIL_SENDER + ')')
    email_ids = email_ids[0].split()

    if email_ids:
        email_id = email_ids[-1]
        _, msg_data = mail.fetch(email_id, "(RFC822)")
        msg = email.message_from_bytes(msg_data[0][1])

        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                if "text/plain" in content_type:
                    body = part.get_payload(decode=True).decode()
                    open_link_with_selenium(body)
        else:
            body = msg.get_payload(decode=True).decode()
            open_link_with_selenium(body)

    mail.logout()


if __name__ == "__main__":
    print("Watcher started...")
    while True:
        try:
            fetch_last_unseen_email()
        except Exception as e:
            print("Unhandled error:", e)
        time.sleep(10)

