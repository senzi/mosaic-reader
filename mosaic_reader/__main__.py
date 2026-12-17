"""Command line interface. Images and candidate data are processed locally."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image

from .demo import simulate
from .geometry import detect, grid
from .joint import joint
from .model import CACHE, generate, load, prepare


def layout(path, manual, shape):
    if manual:
        data = json.loads(manual.read_text("utf-8-sig"))
        rows = [[*row, 0] for row in data["lines"]]
        phase = data.get("grid")
        if phase is not None and (
            len(phase) != 2
            or any(
                not isinstance(j, int) or isinstance(j, bool) or not 0 <= j < 6
                for j in phase
            )
        ):
            raise ValueError("grid requires two integers in 0..5")
    else:
        rows = detect(path)
        phase = None
    if not rows:
        raise ValueError("empty layout")
    for x, y, n, bg, slack in rows:
        if (
            not isinstance(n, int)
            or isinstance(n, bool)
            or n < 1
            or not isinstance(y, int)
            or isinstance(y, bool)
            or y < 0
            or y + 28 > shape[0]
            or x < 0
            or x * 2 % 1
            or x + 28.5 * (n - 1) + 28 > shape[1]
            or bg not in (238, 242)
        ):
            raise ValueError(f"Invalid line {x,y,n,bg}")
    return rows, phase


def read_image(args):
    with Image.open(args.image) as src:
        rgb = np.asarray(src.convert("RGB"), dtype="f")
        compressed = (
            src.format != "PNG" if args.channel == "auto" else args.channel == "Y"
        )
    rows, ph = layout(args.image, args.layout, rgb.shape)
    a = rgb @ [0.299, 0.587, 0.114] if compressed else rgb[:, :, 1]
    if compressed:
        for x, y, n, bg, _ in rows:
            if bg == 242:
                strip = a[
                    max(0, y - 7) : y + 35, max(0, int(x) - 8) : int(x + n * 28.5) + 9
                ]
                strip[:] = 22 + (strip - 22) * 220 / (207.123 - 22)
    sd = args.sd if args.sd is not None else (0.009 if compressed else 0.003)
    return a, rows, ph or grid(a), sd, "Y" if compressed else "G"


def analyze(args, chars, bank):
    a, rows, phase, sd, channel = read_image(args)
    output = dict(grid=phase, sd=sd, channel=channel, width=args.width, lines=[])
    for i, (x, y, n, bg, slack) in enumerate(rows, 1):
        if bg == 238 and x >= 10 and not args.layout:
            bg = float(
                np.clip(np.median(a[y : y + 25, int(x) - 10 : int(x) - 6]), 235, 242)
            )
        offsets = (
            [0]
            if args.layout
            else np.arange(-0.5, min(12, slack + 1) + 0.1, 0.5)
            if slack >= 3
            else [-0.5, 0]
        )
        bounds = (x - 7, int(x + 28.5 * n + max(offsets)) + 2)

        def evaluate(xs):
            return joint(
                a, xs, y, bg, bank, chars, sd, args.width, phase, bounds, args.include
            )

        options = []
        for dx in offsets:
            xs = x + dx + np.arange(n) * 28.5
            text, cost, ranks, independent = evaluate(xs)
            options.append((cost, float(xs[0]), text, ranks, independent))
        best, start, text, ranks, independent = min(options, key=lambda t: t[0])
        line = dict(
            line=i,
            x=start,
            y=y,
            background=bg,
            visual=text,
            independent="".join(chars[h] for h in independent.argmin(1)),
            origins=[dict(x=u, delta=round(cost - best, 3)) for cost, u, *_ in options],
            slots=[],
        )
        for j, row in enumerate(ranks):
            slot = dict(
                position=j + 1,
                x=start + 28.5 * j,
                gap=round(row[1][1], 3),
                candidates=[[t, round(d, 3)] for t, d in row[: args.top]],
            )
            if args.include:
                slot["included"] = {
                    t: dict(rank=k, delta=round(d, 3))
                    for k, (t, d) in enumerate(row, 1)
                    if t in args.include
                }
            if args.punctuation and any(t in chars[-18:] for t, d in row[:3]):
                alternatives = []
                for shift in np.arange(-2, 2.1, 0.5):
                    trial = start + 28.5 * np.arange(n)
                    trial[j] += shift
                    _, cost, r, _ = evaluate(trial)
                    alternatives.extend(
                        (round(cost + d - best, 3), t, float(shift))
                        for t, d in r[j]
                        if t in chars[-18:]
                    )
                slot["punctuation"] = [
                    dict(char=t, dx=dx, delta=d)
                    for d, t, dx in sorted(alternatives)[:10]
                ]
            line["slots"].append(slot)
        output["lines"].append(line)
    return output


def save(result, out):
    out.mkdir(parents=True, exist_ok=True)
    (out / "candidates.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), "utf8"
    )
    with (out / "candidates.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["line", "slot", "x", "y", "gap", "candidates"])
        for line in result["lines"]:
            for slot in line["slots"]:
                w.writerow(
                    [
                        line["line"],
                        slot["position"],
                        slot["x"],
                        line["y"],
                        slot["gap"],
                        " ".join(f"{t}+{d}" for t, d in slot["candidates"]),
                    ]
                )
            print(line["line"], line["visual"])


def demo(args, chars, green, bank):
    args.out.mkdir(parents=True, exist_ok=True)
    _, mask, rows, ids = simulate(green, np.random.default_rng(args.seed), 4)
    args.layout = args.out / "layout.json"
    args.layout.write_text(json.dumps(dict(lines=rows)), "utf8")
    args.image = args.out / ("sample.webp" if args.quality else "sample.png")
    rgb = np.rint(
        22 + (mask.astype(float)[:, :, None] - 22) * np.array([135, 220, 137]) / 220
    ).astype("uint8")
    Image.fromarray(rgb).save(args.image, quality=args.quality)
    result = analyze(args, chars, bank)
    truth = "".join(chars[h] for h in ids)
    (args.out / "truth.txt").write_text(
        "\n".join(truth[i : i + 10] for i in range(0, 40, 10)), "utf8"
    )
    for key in ("independent", "visual"):
        guess = "".join(line[key] for line in result["lines"])
        print(
            key, sum(x == y for x, y in zip(guess, truth, strict=True)), "/", len(ids)
        )
    return result


def main():
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    for cmd, help_text in [
        ("build", "Generate a DirectWrite cache"),
        ("rank", "Rank screenshot candidates"),
        ("demo", "Run a synthetic regression"),
    ]:
        p = subs.add_parser(cmd, help=help_text)
        p.add_argument(
            "--cache", type=Path, default=CACHE, help="local NPZ glyph cache"
        )
        if cmd == "build":
            p.add_argument(
                "--force", action="store_true", help="replace an existing cache"
            )
            continue
        if cmd == "rank":
            p.add_argument("image", type=Path)
            p.add_argument(
                "--layout", type=Path, help="manual JSON with lines and optional grid"
            )
        else:
            p.add_argument("--seed", type=int, default=42)
            p.add_argument(
                "--quality",
                type=int,
                default=0,
                help="0 for PNG, 1..100 for lossy WebP",
            )
        p.add_argument(
            "--out",
            type=Path,
            required=True,
            help="output directory (same names overwritten)",
        )
        p.add_argument(
            "--sd", type=float, help="noise scale, default .003 for G or .009 for Y"
        )
        p.add_argument("--channel", choices=["auto", "G", "Y"], default="auto")
        p.add_argument(
            "--width", type=int, default=48, help="shortlist size per position"
        )
        p.add_argument(
            "--top", type=int, default=12, help="candidates exported per position"
        )
        p.add_argument(
            "--include",
            default="",
            help="also score these characters at every position",
        )
        p.add_argument(
            "--punctuation",
            action="store_true",
            help="probe offsets for likely punctuation",
        )
    args = parser.parse_args()
    try:
        if args.command == "build":
            if args.cache.exists() and not args.force:
                parser.error("cache exists, use --force to replace")
            generate(args.cache)
            print(len(load(args.cache)[0]), "characters")
            return
        if not 1 <= args.top <= args.width <= 256 or len(args.include) > 64:
            parser.error("require 1 <= top <= width <= 256, include <= 64 characters")
        if args.sd is not None and not 0 < args.sd < 1:
            parser.error("sd must be between 0 and 1")
        if args.command == "demo" and not 0 <= args.quality <= 100:
            parser.error("invalid quality")
        chars, green = load(args.cache)
        missing = set(args.include) - set(chars)
        if missing:
            parser.error(f"not in dictionary: {sorted(missing)}")
        bank = prepare(green)
        result = (
            demo(args, chars, green, bank)
            if args.command == "demo"
            else analyze(args, chars, bank)
        )
        save(result, args.out)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
