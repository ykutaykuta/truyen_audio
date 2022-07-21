import argparse
import datetime
import re
import time
from pathlib import Path
from typing import List, Optional

from gtts import gTTS

from tools import *
from video_random import VideoRandom


class Context:
    crawlers = {
        "toanchucphapsu": crawl_toanchucphapsu,
        "toanchucphapsudiban": crawl_toanchucphapsudiban
    }

    def __init__(self, base_dir: str):
        # Constants
        self.atempo = 1.2
        self.volume = 2
        self.pitch = 1.15
        self.sr = 48000
        self.ff_a_adjust = 'ffmpeg.exe -hwaccel auto -i "{{in_file}}" ' \
                           '-af "aresample={sr},asetrate={sr}*{pitch},aresample={sr},atempo={atempo},volume={volume}" ' \
                           '-c:a aac -ac 2 "{{out_file}}" -y'.format(sr=self.sr, pitch=self.pitch, atempo=self.atempo, volume=self.volume)
        self.ff_a_concat = 'ffmpeg.exe -hwaccel auto -f concat -safe 0 -i "{}" -c copy "{}" -y'
        self.ff_gen_video = 'ffmpeg.exe -hwaccel auto -stream_loop -1 -i "{}" -i "{}" -map 0:v -map 1:a -c copy -shortest "{}" -y'
        self.ff_wt = 'ffmpeg.exe -i "{in_file}" -i "{logo_file}" -filter_complex ' \
                     '"[1:v]scale=200:-1[logo],[0:v][logo]overlay=50:50,' \
                     'drawtext=text=\'{text}\':x=200:y=600:fontfile=Halogen.ttf:fontsize=250:fontcolor=red:borderw=10:bordercolor=white:alpha=0.7" ' \
                     '-c:v h264_qsv -c:a aac -ac 2 "{out_file}" -y'
        self.ffprobe_time = 'ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "{}"'
        # Generate folder and file path
        self.base_dir = Path(base_dir)
        self.config_file = self.base_dir.joinpath("config.json")
        self.text_dir = self.base_dir.joinpath("text")
        self.audio_dir = self.base_dir.joinpath("audio")
        self.image_dir = self.base_dir.joinpath("image")
        self.log_file = self.base_dir.joinpath("log.log")
        self.video_sample = self.audio_dir.joinpath('video_sample.mkv')
        self.ykuta_audio = self.audio_dir.joinpath("ykuta.mka")
        self.ykuta_text = self.text_dir.joinpath("ykuta.txt")
        self.v_random: VideoRandom = VideoRandom(str(self.image_dir))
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

    @trace_func
    def cleanup(self):
        for file in self.garbage:
            if file.exists():
                file.unlink()
        self.garbage.clear()

    @trace_func
    def renew_video_sample(self) -> int:
        return self.v_random.gen_random_video(str(self.video_sample))


def time_to_string(seconds: float) -> str:
    ret = str(datetime.timedelta(seconds=int(seconds)))
    return ret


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
            audio_file = create_file_name(ctx, str(ctx.audio_dir), ".mka")
            audio_data.save(audio_file)
            cmd = ctx.ff_a_adjust.format(in_file=audio_file, out_file=ctx.ykuta_audio)
            rc = do_cmd(cmd)
            if rc != 0:
                return rc
    return 0


# read text from 'in_file', do text to speech and save to 'out_file'
@trace_func
def tts(ctx: Context, in_file: str, out_file: str) -> int:
    with open(in_file, "r", encoding="utf-8") as f:
        text_data = f.read().strip()
    if not text_data.endswith(end_string):
        return 1
    # preprocess 'text_data' and split into several 'sentences'
    text_data = text_data.translate({ord(i): '.' for i in '-"~*!\n'})
    logging.info(text_data)
    sentences = re.split("[.:?]", text_data)
    audio_files = list()
    for sentence in sentences:
        sentence = normalize_text(sentence)
        if len(sentence) == 0:
            continue
        audio_file = create_file_name(ctx, str(ctx.audio_dir), ".mka")
        audio_data = gTTS(sentence, lang="vi")
        audio_data.GOOGLE_TTS_MAX_CHARS = 200
        time.sleep(1)
        try:
            audio_data.save(audio_file)
            audio_files.append(audio_file)
        except Exception as e:
            logging.error(f"Error '{e}' when try to tts '{sentence}. Skip to next")
            continue
    files = create_file_name(ctx, str(ctx.text_dir), ".txt")
    with open(files, "w", encoding="utf-8") as f:
        for audio_file in audio_files:
            f.write(f"file '{audio_file}'\n")
    tmp_file = create_file_name(ctx, str(ctx.audio_dir), ".mka")
    cmd = ctx.ff_a_concat.format(files, tmp_file)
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
@trace_func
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


@trace_func
def gen_video(ctx: Context, audio_files: list, final_video: str) -> int:
    # renew sample video first
    rc = ctx.renew_video_sample()
    if rc != 0:
        return rc

    files = create_file_name(ctx, str(ctx.text_dir), ".txt")
    with open(files, "w", encoding="utf-8") as f:
        f.write(f"file '{ctx.ykuta_audio}'\n")
        for audio_file in audio_files:
            f.write(f"file '{audio_file}'\n")
    final_audio = create_file_name(ctx, str(ctx.audio_dir), ".mka")
    cmd = ctx.ff_a_concat.format(files, final_audio)
    rc = do_cmd(cmd)
    if rc != 0:
        return rc
    tmp_video = create_file_name(ctx, str(ctx.audio_dir), ".mkv")
    text = f'{ctx.cfg["begin"]} - {ctx.cfg["end"]}'
    cmd = ctx.ff_gen_video.format(ctx.video_sample, final_audio, tmp_video)
    rc = do_cmd(cmd)
    if rc != 0:
        return rc
    cmd = ctx.ff_wt.format(in_file=tmp_video, logo_file=ctx.cfg["logo_file"], text=text, out_file=final_video)
    rc = do_cmd(cmd)
    if rc != 0:
        return rc
    return 0


def prepare_log(ctx: Context):
    fh = logging.FileHandler(
        filename=str(ctx.log_file),
        mode="w",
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


def parse_arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base_dir", required=True, help="File json contain information to crawl")
    return parser.parse_args()


@trace_func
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
    if title_file.exists():
        title_file.unlink()
    final_video = ctx.audio_dir.joinpath(f"{begin}-{end}.mkv")

    # loop crawl text
    text_files: List[str] = list()
    for chapter in range(begin, end + 1):
        text_file = ctx.text_dir.joinpath(str(chapter) + ".txt")
        audio_file = ctx.audio_dir.joinpath(str(chapter) + ".mka")
        if not text_file.exists():
            title = crawl_and_save(manga, chapter, str(text_file))
        text_files.append(str(text_file))

    # loop text to speech
    audio_files: List[str] = list()
    for chapter in range(begin, end + 1):
        text_file = ctx.text_dir.joinpath(str(chapter) + ".txt")
        audio_file = ctx.audio_dir.joinpath(str(chapter) + ".mka")
        if not audio_file.exists():
            rc = tts(ctx, str(text_file), str(audio_file))
            if rc != 0:
                exit(rc)
        audio_files.append(str(audio_file))

    # loop write title
    duration = 0.0
    for chapter in range(begin, end + 1):
        text_file = ctx.text_dir.joinpath(str(chapter) + ".txt")
        audio_file = ctx.audio_dir.joinpath(str(chapter) + ".mka")
        with open(text_file, "r", encoding="utf-8") as f:
            title = f.readline().rstrip('\n')
        duration_str = time_to_string(duration)
        write_append(f"{duration_str} {title}\n", str(title_file))
        duration += get_audio_duration(ctx, str(audio_file))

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
