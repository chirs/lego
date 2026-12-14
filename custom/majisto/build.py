"""Snow Owl Spire — Majisto's Big Freeze entry. Generates out/snow_owl_spire.ldr and previews.

A frost-bound tree (the Snow Owls' lookout, owl perched on top) beside a snow-buried stone bunker,
after 6066 Camouflaged Outpost. 32x32 white baseplate; x 0..32 left to right, z 0..32 front to back,
y in plates above the baseplate. The front faces -Z.
"""

import sys
from pathlib import Path

from ldr import Model, rot_x

WHITE, LBG, DBG, BLACK = 15, 71, 72, 0
BARK = 70                          # reddish brown
AZURE, DKBLUE = 322, 272
T_CLEAR, T_LBLUE, T_ORANGE = 47, 43, 57
LIMIT = 300
OUT = Path(__file__).parent / "out"

TX, TZ = 20, 18                    # trunk centre (4x4 round, so it spans TX-2..TX+2)
TRUNK_BRICKS = 12
TRUNK_TOP = 3 * TRUNK_BRICKS


def terrain(m):
    m.step("terrain")
    m.put("3811", WHITE, 0, 0, -0.5)


def branch(m, side, y, z_row, length_plate="3710"):
    """Arch growing out of the trunk: leg against the bark, top reaching outward. Snow and leaves at the tip."""
    if side == "left":
        m.put("2339", BARK, TX - 7, z_row, y, rot=270)
        tip_x = TX - 7
    else:
        m.put("2339", BARK, TX + 2, z_row, y, rot=90)
        tip_x = TX + 6
    top = y + 12
    m.put(length_plate, WHITE, TX - 6 if side == "left" else TX + 2, z_row, top)   # snow along the branch
    m.put("2417", WHITE, tip_x - 2, z_row - 2.5, top + 1)                            # frosted leaves at the tip


def roots(m):
    """Upside-down arches: flat top on the snow, curve sweeping up into the trunk."""
    flip = rot_x(180)
    m.put("2339", BARK, TX - 7, TZ - 1, 0, rot=270, mat=flip)
    m.put("2339", BARK, TX + 2, TZ, 0, rot=90, mat=flip)
    m.put("2339", BARK, TX, TZ + 2, 0, rot=180, mat=flip)
    m.put("2339", BARK, TX - 1, TZ - 7, 0, rot=0, mat=flip)


def tree(m):
    m.step("tree")
    roots(m)
    for i in range(TRUNK_BRICKS):
        m.put("87081", BARK, TX - 2, TZ - 2, 3 * i)
    branch(m, "left", 7, TZ - 1)                # low branch: the walkway to the bunker roof
    branch(m, "right", 18, TZ)
    branch(m, "left", 24, TZ + 1)
    # crown: lookout plate, canopy, owl, flag
    m.put("60474", WHITE, TX - 2, TZ - 2, TRUNK_TOP)
    for dx, dz, r in ((-4, -1, 0), (0, 0, 90), (-2, 1, 180)):
        m.put("2417", WHITE, TX + dx, TZ + dz - 2, TRUNK_TOP + 1, rot=r)
    m.put("92084", WHITE, TX - 0.8, TZ - 2.9, TRUNK_TOP + 1)   # owl at the front edge of the lookout
    m.put("3957b", LBG, TX + 1, TZ + 1, TRUNK_TOP + 2)
    m.put("4495b", DKBLUE, TX + 1.3, TZ + 1, TRUNK_TOP + 8)


BX, BZ = 5, 11                     # bunker front-left corner; facade 10 wide
BUNKER_TOP = 18


def bunker(m):
    """Stone facade set into a snowdrift hill (white rock panels), roof flush with the low branch."""
    m.step("bunker")
    m.put("4444", LBG, BX, BZ, 0)                      # windowed wall
    m.put("4444", LBG, BX + 5, BZ, 0)
    m.put("6082", WHITE, BX - 4, BZ - 1, 0, rot=90)    # drift banked against the left side
    m.put("6082", WHITE, BX, BZ + 2, 0, rot=180)       # hill behind
    m.put("3033", WHITE, BX, BZ, BUNKER_TOP)           # roof
    m.put("4445", WHITE, BX + 1, BZ - 0.5, BUNKER_TOP + 1)   # snow sliding off the front


def build():
    m = Model("Snow Owl Spire")
    for section in (terrain, tree, bunker):
        section(m)
    return m


def main():
    m = build()
    OUT.mkdir(exist_ok=True)
    m.write(OUT / "snow_owl_spire.ldr")
    for name, n in m.by_section().items():
        print(f"  {name:10} {n:4}")
    print(f"  {'total':10} {m.count():4} / {LIMIT}")
    for i in m.check():
        print("  !", i)
    if "--render" in sys.argv:
        m.render(OUT / "front.png", yaw_deg=0, pitch_deg=10)
        m.render(OUT / "iso.png", yaw_deg=-35, pitch_deg=25)
        m.render(OUT / "back.png", yaw_deg=145, pitch_deg=25)
    if m.count() > LIMIT:
        sys.exit(f"over the {LIMIT}-part limit")


if __name__ == "__main__":
    main()
