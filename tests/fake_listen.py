"""Stands in for the listening tools: fixed answers, no model files."""

import json
import shutil
import sys

task, *files = sys.argv[1:]
if task == "clean":
    shutil.copyfile(*files)
# A result is always compared with the recording itself, also when the voice came from a cleaned copy of it.
match = 0.81 if files[0].endswith("reference.wav") else 0.5
print(json.dumps({"match": match, "transcribe": "এগুলো শোনা কথা", "clean": 5.5}[task]))
