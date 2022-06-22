import json
import logging
import subprocess
from typing import Tuple

import requests
from bs4 import BeautifulSoup
from bs4.element import Tag

replace_dicts = {
    b'\xe2\x80\x94'.decode("utf-8"): " ",
}

end_string = "???"

annotation_pairs = [
    ("(", ")"),
    ("[", "]"),
    ("{", "}"),
    (b'\xe3\x80\x90'.decode("utf-8"), b'\xe3\x80\x91'.decode("utf-8")),
]


def trace_func(func):
    def new_func(*args, **kwargs):
        print("Begin of function {}".format(func.__name__))
        ret = func(*args, **kwargs)
        print("End of function {}".format(func.__name__))
        return ret
    return new_func


def __replace_str(instr: str):
    outstr = instr
    for key in replace_dicts.keys():
        outstr = outstr.replace(key, replace_dicts.get(key))
    return outstr


def normalize_text(instr: str) -> str:
    outstr = instr
    for pair in annotation_pairs:
        outstr = remove_substring(outstr, pair)
    outstr = __replace_str(outstr)
    outstr = outstr.strip()
    return outstr


def remove_substring(instr: str, pair):
    outstr = instr
    while True:
        first = outstr.find(pair[0])
        second = outstr.find(pair[1])
        if first < 0 or second < 0:
            break
        outstr = outstr.replace(outstr[first:second + 1], "")
    return outstr


def crawl_toanchucphapsu(chapter) -> Tuple[str, str]:
    url = "https://m.truyencv.vn/truyen/toan-chuc-phap-su/chuong-{}/".format(chapter)
    res = requests.get(url=url)
    soup = BeautifulSoup(res.text, "html.parser")
    data = soup.find("script", {"id": "__NEXT_DATA__"}).string
    json_data = json.loads(data)
    data = json_data["props"]["pageProps"]["relayData"][0][1]["data"]["chapter2"]
    title = "Chương {}: {}".format(chapter, data["title"])
    content = data["contentHtml"]
    soup_content = BeautifulSoup(content, "html.parser")
    p_bs4 = soup_content.find("p").find_all("p")
    for ele in p_bs4:
        ele.decompose()
    content = soup_content.text
    return title, content


def crawl_toanchucphapsudiban(chapter) -> Tuple[str, str]:
    url = "https://vtruyen.com/truyen/toan-chuc-phap-su-di-ban/chuong-{}".format(chapter)
    res = requests.get(url=url)
    soup = BeautifulSoup(res.text, "html.parser")
    title = soup.find("div", {"class": "nh-read__title"}).getText().strip()
    div = soup.find("div", {"id": "js-read__content"})
    content = ""
    for idx, ele in enumerate(div.contents):
        if isinstance(ele, Tag):
            if ele.name == "br":
                content += "\n"
        else:
            if str(ele).startswith(". . ."):
                # check and ignore redundant part
                is_end = False
                for i in range(1, 5):
                    if idx + i < len(div.contents):
                        _ele = div.contents[idx + i]
                        if isinstance(_ele, Tag) and _ele.name == "a":
                            is_end = True
                            break
                if is_end:
                    break
            content += str(ele)
    return title, content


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
