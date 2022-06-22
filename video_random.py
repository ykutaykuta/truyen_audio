import random
from enum import Enum
from pathlib import Path

from tools import do_cmd, trace_func


class VideoRandom:
    class Transition(Enum):
        fade = 0
        wipeleft = 1
        wiperight = 2
        wipeup = 3
        wipedown = 4
        slideleft = 5
        slideright = 6
        slideup = 7
        slidedown = 8
        circlecrop = 9
        rectcrop = 10
        distance = 11
        fadeblack = 12
        fadewhite = 13
        radial = 14
        smoothleft = 15
        smoothright = 16
        smoothup = 17
        smoothdown = 18
        circleopen = 19
        circleclose = 20
        vertopen = 21
        vertclose = 22
        horzopen = 23
        horzclose = 24
        dissolve = 25
        pixelize = 26
        diagtl = 27
        diagtr = 28
        diagbl = 29
        diagbr = 30
        hlslice = 31
        hrslice = 32
        vuslice = 33
        vdslice = 34
        hblur = 35
        fadegrays = 36
        wipetl = 37
        wipetr = 38
        wipebl = 39
        wipebr = 40
        squeezeh = 41
        squeezev = 42
        zoomin = 43

        @classmethod
        def to_dict(cls):
            """Returns a dictionary representation of the enum."""
            return {e.name: e.value for e in cls}

        @classmethod
        def keys(cls):
            """Returns a list of all the enum keys."""
            return cls._member_names_

        @classmethod
        def values(cls):
            """Returns a list of all the enum values."""
            return list(cls._value2member_map_.keys())

    def __init__(self, image_dir: str):
        image_path = Path(image_dir)
        self.images = list(image_path.glob("**/*.jpg"))
        self.range_nb_image = range(5, 10)
        self.range_duration = range(120, 240)
        self.range_transition = range(3, 10)
        self.lst_transition = self.Transition.keys()

    @trace_func
    def gen_random_video(self, out_file: str) -> int:
        in_img = ''
        xfade = ''
        nb_image = random.choice(self.range_nb_image)
        for idx in range(nb_image):
            img_in_duration = self.range_duration[-1] + self.range_transition[-1]
            in_img += ' -loop 1 -t {} -i "{}"'.format(img_in_duration, random.choice(self.images))

        trans_duration = random.choice(self.range_transition)
        offset = 0
        xfade += '[0][1]xfade=transition={}:duration={}:offset={}[f1]'.format(random.choice(self.lst_transition), trans_duration, offset)
        for idx in range(1, nb_image - 1):
            offset += random.choice(self.range_duration)
            xfade += ';[f{}][{}]xfade=transition={}:duration={}:offset={}[f{}]'.format(idx, idx + 1, random.choice(self.lst_transition),
                                                                                       trans_duration, offset, idx + 1)
            offset += trans_duration

        out_v_stream = 'f{}'.format(nb_image - 1)
        cmd = 'ffmpeg.exe {} -filter_complex "{}" -map "[{}]" -c:v h264_qsv -r 60 "{}" -y'.format(in_img, xfade, out_v_stream, out_file)
        return do_cmd(cmd)
