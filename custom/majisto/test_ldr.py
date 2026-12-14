import numpy as np

import build
import ldr


def test_yaw_quarter_turns():
    assert np.allclose(ldr.yaw(90) @ [0, 0, -1], [-1, 0, 0])
    assert np.allclose(ldr.yaw(180) @ [1, 0, 0], [-1, 0, 0])


def test_put_anchors_bbox_min_corner_and_bottom():
    m = ldr.Model("t")
    m.put("3001", 15, 3, 5, 6)              # 2x4 brick, bottom at 6 plates
    lo, hi = m.world_bboxes()[0]
    assert np.allclose([lo[0], lo[2]], [60, 100])
    assert np.allclose([hi[0], hi[2]], [140, 140])
    assert np.isclose(hi[1], -6 * ldr.PLATE)


def test_put_rotated_footprint():
    m = ldr.Model("t")
    m.put("3001", 15, 0, 0, rot=90)
    lo, hi = m.world_bboxes()[0]
    assert np.allclose(hi - lo, [40, hi[1] - lo[1], 80])


def test_element_status():
    assert ldr.element_status("3001", 15) == "ok"
    assert ldr.element_status("23996", 15) == "no"


def test_model_within_rules():
    m = build.build()
    assert m.count() <= build.LIMIT
    assert m.check() == []


def test_write_roundtrip(tmp_path):
    m = build.build()
    path = tmp_path / "m.ldr"
    m.write(path)
    lines = [l for l in path.read_text().splitlines() if l.startswith("1 ")]
    assert len(lines) == m.count()
