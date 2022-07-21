import argparse
import json
import os
import re
import time
import traceback
from pathlib import Path

import chromedriver_autoinstaller
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.file_detector import LocalFileDetector
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import WebDriverWait

import loggin


class Context:
    wait_time = 60
    sleep_time = 3
    chapter_range = 5
    use_thumbnail = True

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
        # garbage.append(self.cfg["log_file"])
        garbage.append(self.cfg["title_file"])
        garbage.append(self.cfg["final_video"])
        for ele in garbage:
            file = Path(ele)
            if file.exists():
                file.unlink()
                time.sleep(Context.sleep_time)
        # increase chapter
        self.cfg["begin"] += self.cfg["end"] + 1
        self.cfg["end"] = self.cfg["begin"] + Context.chapter_range - 1


def _wait_for_processing(driver):
    # Wait for processing to complete
    progress_label: WebElement = driver.find_element(By.XPATH, '//*[@id="dialog"]/div/ytcp-animatable[2]/div/div[1]/ytcp-video-upload-progress/span')
    pattern = re.compile(r"(finished processing)|(processing hd.*)|(check.*)")
    last_progress = None
    while True:
        time.sleep(Context.sleep_time)
        current_progress = progress_label.get_attribute("textContent")
        if last_progress != current_progress:
            print(f'Current progress: {current_progress}')
            last_progress = current_progress
        if pattern.match(current_progress.lower()):
            break


def _set_basic_settings(ctx: Context, driver: WebDriver):
    # Title
    title = str(ctx.cfg["template_title"]).format(ctx.cfg["begin"], ctx.cfg["end"])
    title_input: WebElement = WebDriverWait(driver, ctx.wait_time).until(
        ec.element_to_be_clickable((By.XPATH, '//ytcp-social-suggestions-textbox[@label="Title"]//div[@id="textbox"]',))
    )
    for idx in range(5):
        print(f"Current title: {title_input.text}")
        if title_input.text == title:
            break
        title_input.clear()
        title_input.send_keys(title)
        time.sleep(Context.sleep_time)
    print(f"Title '{title}' was set")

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
    if "thumbnail_file" in ctx.cfg and ctx.use_thumbnail:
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


def _set_endcard(ctx: Context, driver: WebDriver):
    print("start of set endcard")
    WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable(
        (By.ID, 'endscreens-button')
    )).click()
    print("button 'Add' was clicked")
    time.sleep(Context.sleep_time)

    element_button: WebElement = driver.find_element(By.ID, 'add-element-menu-button')

    element_button.click()
    time.sleep(Context.sleep_time)
    video_button: WebElement = driver.find_element(By.XPATH, "/html/body/ytcp-text-menu/tp-yt-paper-dialog/tp-yt-paper-listbox/tp-yt-paper-item[1]")
    video_button.click()
    time.sleep(Context.sleep_time)

    element_button.click()
    time.sleep(Context.sleep_time)
    video_button: WebElement = driver.find_element(By.XPATH, "/html/body/ytcp-text-menu/tp-yt-paper-dialog/tp-yt-paper-listbox/tp-yt-paper-item[3]")
    video_button.click()
    time.sleep(Context.sleep_time)

    element_button.click()
    time.sleep(Context.sleep_time)
    video_button: WebElement = driver.find_element(By.XPATH, "/html/body/ytcp-text-menu/tp-yt-paper-dialog/tp-yt-paper-listbox/tp-yt-paper-item[1]")
    video_button.click()
    time.sleep(Context.sleep_time)

    save_button: WebElement = driver.find_element(By.ID, 'save-button')
    save_button.click()
    print("button 'Save' was clicked")
    print("endcard was set")
    time.sleep(Context.wait_time)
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
    _set_endcard(ctx, driver)

    # Go to 'Visibility' tab
    WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable((By.ID, "next-button"))).click()
    print("button 'Next' was clicked")
    WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable((By.ID, "next-button"))).click()
    print("button 'Next' was clicked")

    _wait_for_processing(driver)

    WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable(
        (By.XPATH, '//tp-yt-paper-radio-button[@name="PRIVATE"]')
    )).click()
    print("'Public' was selected")

    time.sleep(Context.sleep_time)
    WebDriverWait(driver, ctx.wait_time).until(ec.element_to_be_clickable((By.ID, "done-button"))).click()
    print('button "Done" was clicked')

    # Wait for the dialog to disappear
    time.sleep(Context.sleep_time)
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
    options = webdriver.ChromeOptions()
    # options.add_argument("user-data-dir=C:\\Users\\{}\\Documents\\User Data".format(os.getlogin()))
    driver = webdriver.Chrome(options=options)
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
        traceback.print_exc()
        exit(1)
    exit(0)


if __name__ == '__main__':
    main()
