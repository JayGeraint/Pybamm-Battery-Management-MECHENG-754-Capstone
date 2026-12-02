"""Fetch and verify the author's notebook and supplementary workbook archives."""
import hashlib
from pathlib import Path
import sys
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile

root = Path(sys.argv[1]).resolve()
root.mkdir(exist_ok=True, parents=True)
files = [
    ("Scripts_to_reproduce_paper.zip", "e720766f5244eee14c8fb840c6821926", "scripts"),
    ("Source_Data.zip", "686c44f88eb26d26956a06c3d144409f", "source_data"),
]
for filename, digest, subdirectory in files:
    url = "https://zenodo.org/records/14995785/files/" + filename + "?download=1"
    with urlopen(url, timeout=180) as response:
        contents = response.read()
    if hashlib.md5(contents).hexdigest() != digest:
        raise ValueError(f"Published MD5 mismatch for {filename}")
    with tempfile.TemporaryFile() as stream:
        stream.write(contents)
        with ZipFile(stream) as archive:
            archive.extractall(root / subdirectory)
    print(f"Verified and extracted {filename}")
