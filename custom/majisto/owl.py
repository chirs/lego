"""Micro snowy owls, under 10 parts, from the common-part vocabulary (see parts.md). Face -Z.

Each variant takes (m, x, z, y): front-left corner in studs, bottom in plates.
Run directly to render the variants side by side to out/owls_*.png.
"""

from pathlib import Path

from ldr import Model, rot_x

WHITE, LBG, BLACK = 15, 71, 0
OUT = Path(__file__).parent / "out"
EYE = "98138pa0"  # round 1x1 tile, yellow eagle eye on white


def eyes_on_headlights(m, xs, z, top):
    """Headlight bricks (4070) with eye tiles on their recessed front studs."""
    for ex in xs:
        m.put("4070", WHITE, ex, z, top - 3)
        m.at(EYE, WHITE, ex + 0.5, z - 0.4, top - 1.75, mat=rot_x(90))


def tufts(m, x_left, x_right, z, y):
    """Cheese slopes rising toward the outer corners."""
    m.put("54200", WHITE, x_left, z, y, rot=270)
    m.put("54200", WHITE, x_right, z, y, rot=90)


def owl_a(m, x, z, y):
    """7 parts: 1x2 body, headlight head, tufts. No beak."""
    m.put("3004", WHITE, x, z, y)
    eyes_on_headlights(m, (x, x + 1), z, y + 6)
    tufts(m, x, x + 1, z, y + 6)


def owl_a2(m, x, z, y):
    """9 parts: A with depth: 2x2 body, back of the head behind the eyes."""
    m.put("3003", WHITE, x, z, y)
    eyes_on_headlights(m, (x, x + 1), z, y + 6)
    m.put("3004", WHITE, x, z + 1, y + 3)
    tufts(m, x, x + 1, z, y + 6)
    m.put("3023", WHITE, x, z + 1, y + 6)


def owl_f(m, x, z, y):
    """9 parts, 3 wide: beak between and below the eyes."""
    m.put("3622", WHITE, x, z, y)
    eyes_on_headlights(m, (x, x + 2), z, y + 6)
    m.put("3024", WHITE, x + 1, z, y + 3)
    m.put("54200", BLACK, x + 1, z, y + 4, rot=0)     # slope faces forward
    tufts(m, x, x + 2, z, y + 6)
    m.put("3024", WHITE, x + 1, z, y + 6)


def owl_f2(m, x, z, y):
    """F with a split body: grey wing bricks either side of a white chest. 11 parts."""
    for bx, c in ((x, LBG), (x + 1, WHITE), (x + 2, LBG)):
        m.put("3005", c, bx, z, y)
    eyes_on_headlights(m, (x, x + 2), z, y + 6)
    m.put("3024", WHITE, x + 1, z, y + 3)
    m.put("54200", BLACK, x + 1, z, y + 4)
    tufts(m, x, x + 2, z, y + 6)
    m.put("3024", WHITE, x + 1, z, y + 6)


def owl_e(m, x, z, y):
    """1 part: LEGO's own owl figure, for comparison."""
    m.put("92084", WHITE, x, z, y)


VARIANTS = [owl_a, owl_a2, owl_f, owl_f2, owl_e]


def main():
    m = Model("owls")
    x = 0
    for v in VARIANTS:
        n = m.count()
        v(m, x, 0, 0)
        print(f"{v.__name__}: {m.count() - n} parts")
        x += 6
    print("check:", m.check())
    OUT.mkdir(exist_ok=True)
    m.render(OUT / "owls_front.png", yaw_deg=0, pitch_deg=6, size=1000)
    m.render(OUT / "owls_iso.png", yaw_deg=-30, pitch_deg=22, size=1000)


if __name__ == "__main__":
    main()
