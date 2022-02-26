import argparse
import json
import re
import time
from pathlib import Path
from time import sleep

from selenium import webdriver
from selenium.common.exceptions import NoSuchElementException, ElementNotInteractableException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.file_detector import LocalFileDetector
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait
import chromedriver_autoinstaller

import loggin


class Context:
    wait_time = 60
    sleep_time = 0.2
    chapter_range = 5

    def __init__(self, base_dir: str):
        self.base_dir = Path(base_dir)
        self.config_file = self.base_dir.joinpath("config.json")
        self.cookies = self.base_dir.joinpath("cookies.json")
        if not self.cookies.exists():
            self.cookies = "cookies.json"
        self.for_kid = False
        # Others
        self.cfg = None

    def read_config(self):
        with open(str(self.config_file), "r", encoding="utf-8") as f:
            self.cfg = json.loads(f.read())


    def save_config(self):
        with open(str(self.config_file), "w", encoding="utf-8") as f:
            f.write(json.dumps(self.cfg, indent=4))


    def cleanup(self):
        # remove redundant file
        garbage = list()
        for ele in self.cfg["text_files"]:
            garbage.append(ele)
        for ele in self.cfg["audio_files"]:
            garbage.append(ele)
        garbage.append(self.cfg["log_file"])
        garbage.append(self.cfg["title_file"])
        garbage.append(self.cfg["final_video"])
        for ele in garbage:
            file = Path(ele)
            if file.exists():
                file.unlink()
                time.sleep(0.2)
        # increase chapter
        self.cfg["begin"] = self.cfg["end"] + 1
        self.cfg["end"] += 5


def _wait_for_processing(driver):
    # Wait for processing to complete
    progress_label: WebElement = driver.find_element(By.XPATH, '//*[@id="dialog"]/div/ytcp-animatable[2]/div/div[1]/ytcp-video-upload-progress/span')
    pattern = re.compile(r"(finished processing)|(processing hd.*)|(check.*)")
    last_progress = None
    while True:
        sleep(5)
        current_progress = progress_label.get_attribute("textContent")
        if last_progress != current_progress:
            print(f'Current progress: {current_progress}')
            last_progress = current_progress
        if pattern.match(current_progress.lower()):
            break


def _set_basic_settings(ctx: Context, driver: WebDriver):
    # Title
    title = str(ctx.cfg["template_title"]).format(ctx.cfg["begin"], ctx.cfg["end"])
    title_input: WebElement = WebDriverWait(driver, 60).until(
        ec.element_to_be_clickable((By.XPATH, '//ytcp-social-suggestions-textbox[@label="Title"]//div[@id="textbox"]',))
    )
    title_input.clear()
    title_input.send_keys(title)
    print("title was set")

    # Descriptions
    with open(ctx.cfg["title_file"], "r", encoding="utf--8") as f:
        data = f.read()
    description = str(ctx.cfg["template_desc"]).format(data)
    description_input: WebElement = driver.find_element(By.XPATH, '//ytcp-social-suggestions-textbox[@label="Description"]//div[@id="textbox"]')
    description_input.send_keys(description)
    print("descriptions was set")

    # Playlist
    playlist = ctx.cfg["playlist"]
    driver.find_element(By.XPATH, '//ytcp-video-metadata-playlists/ytcp-text-dropdown-trigger/ytcp-dropdown-trigger').click()
    WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable(
        (By.XPATH, f'//ytcp-checkbox-group[@id="playlists-list"]//ytcp-checkbox-lit[@test-id="{playlist}"]')
    )).click()
    driver.find_element(By.XPATH, '//ytcp-playlist-dialog//ytcp-button[@label="Done"]').click()
    print("playlist was set")

    # Made for kids
    WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable(
        (By.NAME, "VIDEO_MADE_FOR_KIDS_MFK" if ctx.for_kid else "VIDEO_MADE_FOR_KIDS_NOT_MFK")
    )).click()
    print("marked video was not for kids")

    # Thumbnail
    thumbnail_file = ctx.cfg["thumbnail_file"]
    thumbnail_input: WebElement = driver.find_element(By.CSS_SELECTOR, "input#file-loader")
    if thumbnail_file:
        thumbnail_input.send_keys(thumbnail_file)
        print("thumbnail was set")


def _set_advanced_settings(ctx: Context, driver: WebDriver):
    # Press button 'SHOW MORE'
    driver.find_element(By.ID, "toggle-button").click()
    print("button 'Show More' was clicked")

    tags_input: WebElement = WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable((By.ID, 'text-input')))
    tags = ctx.cfg["tags"]
    tags_input.send_keys(tags)
    print("tags was set")


def _set_endcard(ctx: Context, driver: WebDriver, start: int = 1) -> int:
    print("start of set endcard")
    WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable(
        (By.ID, 'endscreens-button')
    )).click()
    print("button 'add' was clicked")

    WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable(
        (By.ID, 'import-endscreen-from-video-button')
    )).click()
    print('button "import from video" was clicked')

    save_button: WebElement = driver.find_element(By.ID, 'save-button')
    plugin_message: WebElement = driver.find_element(By.ID, 'plugin-message')
    for i in range(start, ctx.wait_time):
        try:
            # Select endcard type from last video or first suggestion if no prev. video
            WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable(
                (By.XPATH, f'//*[@id="dialog"]/div[2]/div/div/div/ytcp-entity-card[{i}]')
            )).click()
            sleep(1)

            if plugin_message.get_attribute("textContent") == "Elements can only be placed within the last 20 seconds of the video":
                WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable(
                    (By.ID, 'discard-button')
                )).click()
                return i + 1

            if save_button.get_attribute("disabled") is None:
                break
        except (NoSuchElementException, ElementNotInteractableException):
            print("Couldn't find endcard button. Retry in 3s!")
            sleep(3)
    print("endcard was selected")
    save_button.click()
    print("button 'Save' was clicked")
    print("endcard was set")
    sleep(ctx.wait_time)
    return 0


def upload_file(ctx: Context, driver: WebDriver):
    final_video = ctx.cfg["final_video"]
    WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable((By.CSS_SELECTOR, "ytcp-button#create-icon"))).click()
    print("button 'Create' was clicked")
    WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable((By.XPATH, '//tp-yt-paper-item[@test-id="upload-beta"]'))).click()
    print("button 'Upload Videos' was clicked")
    video_input = driver.find_element(By.XPATH, '//input[@type="file"]')
    video_input.send_keys(final_video)
    print("video for uploading was selected")
    _set_basic_settings(ctx, driver)
    _set_advanced_settings(ctx, driver)

    # Go to 'Video elements' tab
    WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable((By.ID, "next-button"))).click()
    print("button 'Next' was clicked")
    start = _set_endcard(ctx, driver)
    if start != 0:
        sleep(1)
        _set_endcard(ctx, driver, start)

    # Go to 'Visibility' tab
    WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable((By.ID, "next-button"))).click()
    print("button 'Next' was clicked")
    WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable((By.ID, "next-button"))).click()
    print("button 'Next' was clicked")

    _wait_for_processing(driver)

    WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable(
        (By.XPATH, '//tp-yt-paper-radio-button[@name="PUBLIC"]')
    )).click()
    print("'Public' was selected")

    sleep(1)
    WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable((By.ID, "done-button"))).click()
    print('button "Done" was clicked')

    # Wait for the dialog to disappear
    sleep(5)
    print("Upload is complete")


def parse_arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base_dir", required=True, help="File json contain information to crawl")
    return parser.parse_args()


def main():
    chromedriver_autoinstaller.install()
    args = parse_arguments()
    ctx: Context = Context(args.base_dir)
    ctx.read_config()
    driver = webdriver.Chrome()
    driver.set_window_rect(0, 0, 1920, 1080)
    loggin.login_using_cookie_file(driver, str(ctx.cookies))
    driver.get("https://www.youtube.com")
    assert "YouTube" in driver.title
    try:
        loggin.confirm_logged_in(driver)
        print("login confirmed")
        driver.get("https://studio.youtube.com")
        assert "Channel dashboard" in driver.title
        driver.file_detector = LocalFileDetector()
        upload_file(ctx, driver)
        ctx.cleanup()
        ctx.save_config()
    except Exception as e:
        driver.close()
        print(f"Failed to upload video with Exception '{e}'")
        print("Context", ctx)
        exit(1)
    exit(0)


if __name__ == '__main__':
    main()
