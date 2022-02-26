import argparse
import datetime
import logging
import re
import subprocess
import time
import traceback
from pathlib import Path
from typing import List, Optional

from gtts import gTTS

from tools import *


class Context:
    crawlers = {
        "toanchucphapsu": crawl_toanchucphapsu,
        "toanchucphapsudiban": crawl_toanchucphapsudiban
    }
    def __init__(self, base_dir: str):
        # Constants
        self.atempo = 1.2
        self.volume = 2
        self.pitch = 1.2
        self.sr = 48000
        self.ff_a_adjust = 'ffmpeg.exe -i "{{in_file}}" -af "aresample={sr},asetrate={sr}*{pitch},aresample={sr},atempo={atempo},volume={volume}" -ac 2 "{{out_file}}" -y'.format(
            sr=self.sr, pitch=self.pitch, atempo=self.atempo, volume=self.volume
        )
        self.ff_concat = 'ffmpeg.exe -f concat -safe 0 -i "{}" -c copy "{}" -y'
        self.ff_gen_video = 'ffmpeg.exe -threads 4 -stream_loop -1 -i "{}" -i "{}" -map 0:v -map 1:a -c copy -shortest "{}" -y'
        self.ffprobe_time = 'ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "{}"'
        self.text_ext = ".txt"
        self.audio_ext = ".mp3"
        # Generate folder and file path
        self.base_dir = Path(base_dir)
        self.config_file = self.base_dir.joinpath("config.json")
        self.text_dir = self.base_dir.joinpath("text")
        self.audio_dir = self.base_dir.joinpath("audio")
        self.log_file = self.base_dir.joinpath("log.log")
        self.video_sample = self.audio_dir.joinpath('video_sample.mp4')
        self.ykuta_audio = self.audio_dir.joinpath("ykuta.mp3")
        self.ykuta_text = self.text_dir.joinpath("ykuta.txt")
        # Some things that need to be cleaned up at the end
        self.garbage: List[Path] = list()
        # Others
        self.cfg = None

    def read_config(self):
        with open(str(self.config_file), "r", encoding="utf-8") as f:
            self.cfg = json.loads(f.read())

    def save_config(self):
        with open(str(self.config_file), "w", encoding="utf-8") as f:
            f.write(json.dumps(self.cfg, indent=4))

    def cleanup(self):
        for file in self.garbage:
                if file.exists():
                    file.unlink()
        self.garbage.clear()


def time_to_string(seconds: float) -> str:
    ret = str(datetime.timedelta(seconds=int(seconds)))
    return ret


def do_cmd(cmd: str) -> int:
    logging.info(cmd)
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, shell=True)
    while True:
        output = p.stdout.readline()
        if output == '' and p.poll() is not None:
            break
        logging.info(output.strip())
    rc = p.poll()
    return rc


def get_audio_duration(ctx: Context, in_file: str) -> float:
    cmd = ctx.ffprobe_time.format(in_file)
    output = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, shell=True)
    duration = float(output.stdout)
    return duration


def write_append(data: str, file: str):
    with open(file, "a", encoding="utf-8") as f:
        f.write(data)


def prepare(ctx: Context) -> int:
    if not ctx.ykuta_audio.exists():
        if not ctx.ykuta_text.exists():
            return 1
        with open(str(ctx.ykuta_text), "r", encoding="utf-8") as f:
            text_data = f.read()
            audio_data = gTTS(text_data, lang='vi')
            time.sleep(1)
            audio_file = create_file_name(ctx, str(ctx.audio_dir), ctx.audio_ext)
            audio_data.save(audio_file)
            cmd = ctx.ff_a_adjust.format(in_file=audio_file, out_file=ctx.ykuta_audio)
            rc = do_cmd(cmd)
            if rc != 0:
                return rc
    return 0


# read text from 'in_file', do text to speech and save to 'out_file'
def tts(ctx: Context, in_file: str, out_file: str) -> int:
    with open(in_file, "r", encoding="utf-8") as f:
        text_data = f.read()
    # preprocess 'text_data' and split into several 'sentences'
    text_data = text_data.translate({ord(i): '.' for i in '-"~*!\n'})
    sentences = re.split("[,.:?]", text_data)
    audio_files = list()
    for sentence in sentences:
        sentence = normalize_text(sentence)
        if len(sentence) == 0:
            continue
        audio_file = create_file_name(ctx, str(ctx.audio_dir), ctx.audio_ext)
        audio_data = gTTS(sentence, lang="vi")
        time.sleep(1)
        try:
            audio_data.save(audio_file)
            audio_files.append(audio_file)
        except Exception as e:
            logging.error(f"Error '{e}' when try to tts '{sentence}. Skip to next")
            continue
    files = create_file_name(ctx, str(ctx.text_dir), ctx.text_ext)
    with open(files, "w", encoding="utf-8") as f:
        for audio_file in audio_files:
            f.write(f"file '{audio_file}'\n")
    tmp_file = create_file_name(ctx, str(ctx.audio_dir), ctx.audio_ext)
    cmd = ctx.ff_concat.format(files, tmp_file)
    rc = do_cmd(cmd)
    if rc != 0:
        return rc
    cmd = ctx.ff_a_adjust.format(in_file=tmp_file, out_file=out_file)
    rc = do_cmd(cmd)
    if rc != 0:
        return rc
    return 0


# crawl data for 'chapter' and save content into 'out_file', the title will be returned
# 'manga' specify crawl function
def crawl_and_save(manga: str, chapter: int, out_file: str) -> Optional[str]:
    crawl = Context.crawlers.get(manga)
    if not crawl:
        logging.error(f"Error have no crawl function for manga '{manga}'")
        return None
    title, content = crawl(chapter)
    with open(out_file, "w", encoding="utf-8") as f:
        f.write(title + "\n")
        f.write(content)
    return title


def gen_video(ctx: Context, audio_files: list, final_video: str) -> int:
    files = create_file_name(ctx, str(ctx.text_dir), ctx.text_ext)
    with open(files, "w", encoding="utf-8") as f:
        f.write(f"file '{ctx.ykuta_audio}'\n")
        for audio_file in audio_files:
            f.write(f"file '{audio_file}'\n")
    final_audio = create_file_name(ctx, str(ctx.audio_dir), ctx.audio_ext)
    cmd = ctx.ff_concat.format(files, final_audio)
    rc = do_cmd(cmd)
    if rc != 0:
        return rc
    cmd = ctx.ff_gen_video.format(ctx.video_sample, final_audio, final_video)
    rc = do_cmd(cmd)
    if rc != 0:
        return rc
    return 0


def prepare_log(ctx: Context):
    fh = logging.FileHandler(
        filename=str(ctx.log_file),
        mode="a",
        encoding="utf-8"
    )
    logging.basicConfig(
        format="%(asctime)s __ %(levelname)s __ %(message)s",
        datefmt="%d-%b-%Y %H:%M:%S",
        level=logging.INFO,
        handlers=[fh]
    )


def create_file_name(ctx: Context, parent_dir: str, file_ext: str) -> str:
    file_name = str(time.time_ns()) + file_ext
    file_path = Path(parent_dir).joinpath(file_name)
    ctx.garbage.append(file_path)
    return str(file_path)


def g_tts(in_text: str, out_file: str) -> bool:
    text_data = normalize_text(in_text)
    if len(text_data) == 0:
        return False
    audio_data = gTTS(text_data, lang='vi')
    try:
        audio_data.save(out_file)
    except Exception as e:
        logging.error(f"Error '{e}' when try to tts '{in_text}' and save to '{out_file}'. Skip to next")


def parse_arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base_dir", required=True, help="File json contain information to crawl")
    return parser.parse_args()


def main():
    args = parse_arguments()
    ctx = Context(args.base_dir)
    prepare_log(ctx)
    ctx.read_config()
    manga = ctx.cfg["manga"]
    begin = ctx.cfg["begin"]
    end = ctx.cfg["end"]
    rc = prepare(ctx)
    if rc != 0:
        exit(rc)
    title_file = ctx.text_dir.joinpath("titles.txt")
    final_video = ctx.audio_dir.joinpath(f"{begin}-{end}.mp4")
    audio_files: List[str] = list()
    text_files: List[str] = list()
    duration = 0.0
    for chapter in range(begin, end + 1):
        text_file = ctx.text_dir.joinpath(str(chapter) + ctx.text_ext)
        audio_file = ctx.audio_dir.joinpath(str(chapter) + ctx.audio_ext)
        if text_file.exists():
            with open(text_file, "r", encoding="utf-8") as f:
                title = f.readline()
        else:
            title = crawl_and_save(manga, chapter, str(text_file))
        if not audio_file.exists():
            rc = tts(ctx, str(text_file), str(audio_file))
            if rc != 0:
                exit(rc)
        duration_str = time_to_string(duration)
        write_append(f"{duration_str} {title}\n", str(title_file))
        duration += get_audio_duration(ctx, str(audio_file))
        text_files.append(str(text_file))
        audio_files.append(str(audio_file))
    rc = gen_video(ctx, audio_files, str(final_video))
    if rc != 0:
        exit(rc)
    ctx.cfg["final_video"] = str(final_video)
    ctx.cfg["title_file"] = str(title_file)
    ctx.cfg["log_file"] = str(ctx.log_file)
    ctx.cfg["text_files"] = text_files
    ctx.cfg["audio_files"] = audio_files
    ctx.save_config()
    ctx.cleanup()


if __name__ == '__main__':
    main()
