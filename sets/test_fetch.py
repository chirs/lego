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


def test_load_table_types_numeric_columns(tmp_path):
    gz = tmp_path / "inventory_parts.csv.gz"
    with gzip.open(gz, "wt", newline="") as f:
        f.write("inventory_id,part_num,color_id,quantity,is_spare\n1,3004,15,10,f\n1,3004a,0,9,f\n")
    db = sqlite3.connect(":memory:")
    fetch.load_table(db, "inventory_parts", gz)
    rows = db.execute("SELECT part_num, quantity FROM inventory_parts ORDER BY quantity DESC").fetchall()
    assert rows == [("3004", 10), ("3004a", 9)]
