"""Stands in for the listening tools: fixed answers, no model files."""

import json
import re
import shutil
import sys
import unicodedata

import soundfile as sf

task, *files = sys.argv[1:]
if task == "clean":
    shutil.copyfile(*files)
# A result is always compared with the recording itself, also when the voice came from a cleaned copy of it.
match = 0.81 if files[0].endswith("reference.wav") else 0.5
heard = {"words": "এগুলো শোনা কথা", "end": None}
if task == "transcribe" and len(files) > 1:  # somebody reads a text: every sentence takes four seconds
    seconds, script = sf.info(files[0]).duration, unicodedata.normalize("NFC", files[1])
    sentences = re.split(r"(?<=[।.!?]) ", script)[: round(seconds) // 4]
    end = 4.0 * len(sentences)
    heard = {"words": " ".join(sentences), "end": end if seconds > end + 0.5 else None}
print(json.dumps({"match": match, "transcribe": heard, "clean": 5.5}[task]))
