"""Download the set libraries into sets/: Rebrickable inventories and LDraw OMR models.

    python3 sets/fetch.py rebrickable   # CSV dumps -> sets/rebrickable/rebrickable.db
    python3 sets/fetch.py omr           # every OMR model -> sets/omr/*.mpd (resumable)

Rebrickable refreshes its dumps monthly; rerun to rebuild. The OMR has no bulk download, so models
come one at a time from the endpoint its 3D viewer uses (library.ldraw.org/webgl/omr/<model id>),
at one request a second. sets/omr/index.tsv maps model ids to files; ids already there are skipped.
Ids the server errors on (after retries) go to sets/omr/failed.tsv and are tried again next run.
"""

import base64
import csv
import gzip
import json
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
UA = {"User-Agent": "lego-library-fetch/1.0"}

RB_DIR = HERE / "rebrickable"
RB_URL = "https://cdn.rebrickable.com/media/downloads/{}.csv.gz"
RB_TABLES = ["themes", "colors", "part_categories", "parts", "part_relationships", "elements",
             "sets", "minifigs", "inventories", "inventory_parts", "inventory_sets", "inventory_minifigs"]
RB_INTEGER = {"id", "version", "quantity", "year", "num_parts", "color_id", "theme_id", "parent_id",
              "inventory_id", "part_cat_id", "y1", "y2"}
RB_INDEXES = ["inventories(set_num)", "inventory_parts(inventory_id)", "inventory_parts(part_num)",
              "inventory_parts(color_id)", "sets(theme_id)", "elements(part_num, color_id)"]

OMR_DIR = HERE / "omr"
OMR_URL = "https://library.ldraw.org/webgl/omr/{}"
OMR_STOP_AFTER = 200          # consecutive missing ids before assuming the end


def get(url, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if i == tries - 1:
                raise
        except (urllib.error.URLError, TimeoutError):
            if i == tries - 1:
                raise
        time.sleep(5 * 2 ** i)


# ---------------------------------------------------------------- rebrickable

def load_table(db, name, gz_path):
    with gzip.open(gz_path, "rt", encoding="utf-8", newline="") as f:
        rows = csv.reader(f)
        header = next(rows)
        cols = ", ".join(f'"{c}" {"INTEGER" if c in RB_INTEGER else "TEXT"}' for c in header)
        db.execute(f'CREATE TABLE "{name}" ({cols})')
        db.executemany(f'INSERT INTO "{name}" VALUES ({", ".join("?" * len(header))})', rows)


def rebrickable():
    RB_DIR.mkdir(exist_ok=True)
    for t in RB_TABLES:
        print(f"download {t}", flush=True)
        (RB_DIR / f"{t}.csv.gz").write_bytes(get(RB_URL.format(t)))
    db_path = RB_DIR / "rebrickable.db"
    tmp = db_path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    for t in RB_TABLES:
        load_table(db, t, RB_DIR / f"{t}.csv.gz")
    for i, ix in enumerate(RB_INDEXES):
        db.execute(f"CREATE INDEX ix{i} ON {ix}")
    db.commit()
    db.close()
    tmp.replace(db_path)
    print(f"wrote {db_path}")


# ---------------------------------------------------------------- omr

OFFICIAL = re.compile(rb"^0 !LDRAW_ORG (Part|Subpart|Primitive|8_Primitive|48_Primitive|Shortcut)\b",
                      re.MULTILINE)
LDRAW = Path("/Applications/Studio 2.0/ldraw")
LIBRARY = [LDRAW / "parts", LDRAW / "p", LDRAW / "UnOfficial/parts", LDRAW / "UnOfficial/p"]


def in_library(name):
    n = name.strip().lower().replace("\\", "/")
    return any((d / n).exists() for d in LIBRARY)


def strip_bundled(mpd):
    """The viewer appends the library parts, subparts and primitives the model uses; drop those blocks
    (official ones by header, unofficial ones if Studio's library has them). What stays is the file
    as authored, plus any geometry that exists nowhere else."""
    blocks = re.split(rb"(?m)^(?=0 FILE )", mpd)

    def bundled(b):
        name = b.split(b"\n", 1)[0][7:].decode("utf-8", "ignore")
        return OFFICIAL.search(b) or in_library(name)

    return b"".join(b for i, b in enumerate(blocks) if i <= 1 or not bundled(b))


def omr_files(payload):
    """The viewer's JSON maps file names to data URIs; keep the model, drop the bundled ldconfig."""
    out = {}
    for name, uri in json.loads(payload).items():
        if name.lower() == "ldconfig.ldr":
            continue
        out[Path(name).name] = strip_bundled(base64.b64decode(uri.split(",", 1)[1]))
    return out


def omr():
    OMR_DIR.mkdir(exist_ok=True)
    index = OMR_DIR / "index.tsv"
    done = set()
    if index.exists():
        done = {int(line.split("\t")[0]) for line in index.read_text().splitlines() if line}
    model_id, misses, saved = 0, 0, 0
    with index.open("a") as idx:
        while misses < OMR_STOP_AFTER:
            model_id += 1
            if model_id in done:
                misses = 0
                continue
            try:
                payload = get(OMR_URL.format(model_id))
            except urllib.error.HTTPError as e:
                print(f"model {model_id}: HTTP {e.code}, skipped", flush=True)
                with (OMR_DIR / "failed.tsv").open("a") as failed:
                    failed.write(f"{model_id}\t{e.code}\n")
                misses = 0
                continue
            time.sleep(1)
            if payload is None:
                misses += 1
                continue
            misses = 0
            for name, data in omr_files(payload).items():
                (OMR_DIR / name).write_bytes(data)
                idx.write(f"{model_id}\t{name}\n")
                saved += 1
            idx.flush()
            if saved and saved % 50 == 0:
                print(f"model {model_id}: {saved} saved", flush=True)
    print(f"done at model {model_id - misses}: {saved} new files, {len(done)} already had")


if __name__ == "__main__":
    {"rebrickable": rebrickable, "omr": omr}[sys.argv[1]]()
