import base64
import gzip
import json
import sqlite3

import fetch


def test_omr_files_decodes_model_and_drops_ldconfig():
    mpd = b"0 FILE 6054-1.mpd\r\n1 0 0 0 0 1 0 0 0 1 0 0 0 1 3004.dat\r\n"
    payload = json.dumps({
        "6054-1.mpd": "data:text/plain;base64," + base64.b64encode(mpd).decode(),
        "ldconfig.ldr": "data:text/plain;base64," + base64.b64encode(b"0 config").decode(),
    })
    assert fetch.omr_files(payload) == {"6054-1.mpd": mpd}


def test_strip_bundled_keeps_model_and_unofficial_blocks():
    model = b"0 FILE 6054 - Main.ldr\r\n0 !LDRAW_ORG Model\r\n1 0 0 0 0 1 0 0 0 1 0 0 0 1 3004.dat\r\n"
    custom = b"0 FILE 6054 - 14395.dat\r\n0 !LDRAW_ORG Unofficial_Part\r\n3 16 0 0 0 1 0 0 0 1 0\r\n"
    part = b"0 FILE 3004.dat\r\n0 !LDRAW_ORG Part UPDATE 2004-01\r\n1 16 0 0 0 1 0 0 0 1 0 0 0 1 stud.dat\r\n"
    prim = b"0 FILE stud.dat\r\n0 !LDRAW_ORG Primitive UPDATE 2012-01\r\n4 16 0 0 0 1 0 0 1 1 0 0 1 0\r\n"
    assert fetch.strip_bundled(model + part + custom + prim) == model + custom


def test_load_table_types_numeric_columns(tmp_path):
    gz = tmp_path / "inventory_parts.csv.gz"
    with gzip.open(gz, "wt", newline="") as f:
        f.write("inventory_id,part_num,color_id,quantity,is_spare\n1,3004,15,10,f\n1,3004a,0,9,f\n")
    db = sqlite3.connect(":memory:")
    fetch.load_table(db, "inventory_parts", gz)
    rows = db.execute("SELECT part_num, quantity FROM inventory_parts ORDER BY quantity DESC").fetchall()
    assert rows == [("3004", 10), ("3004a", 9)]
