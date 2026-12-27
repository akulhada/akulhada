"""Draws the profile images. Edit profile.json, then run: python build.py
Uses only the Python standard library. With GITHUB_TOKEN set, it first
refreshes data/activity.json from GitHub's contribution calendar."""
import base64, datetime as dt, json, math, os, pathlib, urllib.request
from html import escape

ROOT = pathlib.Path(__file__).parent
P = json.loads((ROOT / "profile.json").read_text())
ACT = ROOT / "data" / "activity.json"
AMBER = "#F2B632"


def refresh():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        return
    q = ("query($l:String!){user(login:$l){contributionsCollection{contributionCalendar"
         "{weeks{contributionDays{date contributionCount}}}}}}")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": q, "variables": {"l": P["login"]}}).encode(),
        {"Authorization": "bearer " + token, "User-Agent": P["login"]})
    res = json.load(urllib.request.urlopen(req, timeout=30))
    if res.get("errors"):
        raise SystemExit(res["errors"])
    weeks = res["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = {d["date"]: d["contributionCount"] for w in weeks for d in w["contributionDays"]
            if d["contributionCount"]}
    ACT.write_text(json.dumps({"source": "contributions", "days": days}, indent=1))


def stats(today):
    raw = json.loads(ACT.read_text())
    start = today - dt.timedelta(days=363)
    days = {dt.date.fromisoformat(k): v for k, v in raw["days"].items()}
    days = {k: v for k, v in days.items() if start <= k <= today}
    one = dt.timedelta(days=1)
    longest = run = 0
    weeks = [0] * 52
    for i in range(364):
        n = days.get(start + one * i, 0)
        weeks[i // 7] += n
        run = run + 1 if n else 0
        longest = max(longest, run)
    # Today still counts as open: a streak survives until a full day is missed.
    d = today if days.get(today) else today - one
    current = 0
    while days.get(d):
        current += 1
        d -= one
    return dict(weeks=weeks, longest=longest, current=current,
                total=sum(days.values()), source=raw["source"])


def font(name, family, weight, style="normal"):
    b = base64.b64encode((ROOT / "fonts" / f"{name}.woff2").read_bytes()).decode()
    return (f"@font-face{{font-family:{family};font-weight:{weight};font-style:{style};"
            f"src:url(data:font/woff2;base64,{b})}}")


CSS = (font("serif", "S", 600) + font("serif-italic", "S", 500, "italic")
       + font("sans", "D", 400) + font("sans-bold", "D", 600)
       + ".s{font-family:S,Georgia,serif;font-weight:600}.i{font-family:S,Georgia,serif;font-style:italic;font-weight:500}"
         ".d{font-family:D,Arial,sans-serif}.b{font-family:D,Arial,sans-serif;font-weight:600}")


def t(x, y, s, size, cls="d", fill="#fff", anchor="start"):
    return f'<text x="{x:g}" y="{y:g}" class="{cls}" font-size="{size}" fill="{fill}" text-anchor="{anchor}">{escape(str(s))}</text>'


def svg(w, h, body, label, css=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
            f'aria-label="{escape(label, quote=True)}"><style>{CSS}{css}</style>{body}</svg>')


def plural(n, word):
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def owl(x, y, s, awake):
    """Original owl, feet at (x, y)."""
    g = [f'<g transform="translate({x} {y}) scale({s})">',
         '<path d="M-13 -8 L-9 30 L0 24 L9 30 L13 -8Z" fill="#C9B79A"/>',
         '<path d="M-41 -70 C-46 -28 -28 2 0 2 C28 2 46 -28 41 -70 C40 -98 -40 -98 -41 -70Z" fill="#EADFCB"/>',
         '<path d="M-41 -72 C-56 -40 -44 -10 -20 -2 C-24 -26 -26 -48 -41 -72Z" fill="#B59F7C"/>',
         '<path d="M41 -72 C56 -40 44 -10 20 -2 C24 -26 26 -48 41 -72Z" fill="#B59F7C"/>']
    for row, xs in ((-40, (-12, 0, 12)), (-28, (-6, 6)), (-16, (0,))):
        g += [f'<path d="M{a-4} {row} q4 6 8 0" fill="none" stroke="#B59F7C" stroke-width="2.4" stroke-linecap="round"/>' for a in xs]
    g += ['<path d="M-42 -76 C-44 -100 -46 -110 -40 -120 C-30 -108 -16 -106 0 -106 C16 -106 30 -108 40 -120 C46 -110 44 -100 42 -76 C40 -54 16 -48 0 -52 C-16 -48 -40 -54 -42 -76Z" fill="#B59F7C"/>',
          '<circle cx="-18" cy="-78" r="20" fill="#FBF6EC"/><circle cx="18" cy="-78" r="20" fill="#FBF6EC"/>']
    for ex in (-18, 18):
        if awake:
            g.append(f'<g class="eye"><circle cx="{ex}" cy="-78" r="12.5" fill="{AMBER}"/><circle cx="{ex}" cy="-78" r="6.5" fill="#1B1B1B"/><circle cx="{ex+2.5}" cy="-81" r="2" fill="#fff"/></g>')
        else:
            g.append(f'<path d="M{ex-10} -78 q10 9 20 0" fill="none" stroke="#3A2F20" stroke-width="3" stroke-linecap="round"/>')
    g += ['<path d="M-5 -70 L5 -70 L0 -58Z" fill="#D98E1F"/>']
    for fx in (-11, 11):
        g.append(f'<path d="M{fx-6} 0 v6 M{fx} 0 v8 M{fx+6} 0 v6" stroke="#D98E1F" stroke-width="4" stroke-linecap="round"/>')
    return "".join(g) + "</g>"


def hero(theme, narrow, st):
    bg = P["theme"][theme]
    pale, soft = "#F4F8F6", "#BFD8D4"
    w, h = (400, 470) if narrow else (816, 344)
    x0, x1, yb = (24, 270, 356) if narrow else (40, 606, 232)
    ox, os_ = (328, 1.0) if narrow else (704, 1.32)
    b = [f'<rect width="{w}" height="{h}" rx="6" fill="{bg}"/>']
    if narrow:
        b += [t(24, 72, P["name"], 46, "s", pale)] + [t(24, 112 + 27 * i, l, 20, "d", soft) for i, l in enumerate(P["role"])]
    else:
        b += [t(38, 84, P["name"], 68, "s", pale)] + [t(40, 122 + 27 * i, l, 21, "d", soft) for i, l in enumerate(P["role"])]
    end = w
    b.append(f'<path d="M0 {yb+5} C{w*.25:g} {yb-5} {w*.5:g} {yb+6} {end} {yb-4} L{end} {yb+10} C{w*.5:g} {yb+13} {w*.25:g} {yb+2} 0 {yb+9}Z" fill="#8A6B47"/>')
    top = max(st["weeks"]) or 1
    for i, n in enumerate(st["weeks"]):
        x = x0 + (x1 - x0) * i / 51
        up = -1 if i % 2 else 1
        if not n:
            b.append(f'<circle cx="{x:.1f}" cy="{yb+3}" r="1.6" fill="{soft}"/>')
            continue
        L = (12 + 26 * math.sqrt(n / top)) * (0.8 if narrow else 1)
        k = L * .34
        b.append(f'<path transform="translate({x:.1f} {yb+3+up*3}) rotate({180-28 if up>0 else 28})" d="M0 0 C{k:.1f} {-L*.3:.1f} {k:.1f} {-L*.7:.1f} 0 {-L:.1f} C{-k:.1f} {-L*.7:.1f} {-k:.1f} {-L*.3:.1f} 0 0Z" fill="{P["theme"]["accent_on_dark"]}"/>')
    b.append(owl(ox, yb - 6, os_, st["current"] > 0))
    head = f'{plural(st["current"], "day")} on watch' if st["current"] else "The owl is resting"
    line2 = f'Longest streak: {plural(st["longest"], "day")}'
    line3 = f'{st["total"]:,} {st["source"]} in the last 12 months'
    note = "Each leaf is a week I shipped code. Bigger leaf, more work."
    if narrow:
        b += [t(24, 408, head, 22, "s", pale), t(24, 432, f"{line2}.", 15, "d", soft), t(24, 453, line3, 15, "d", soft)]
    else:
        b += [t(40, 300, head, 24, "s", pale), t(40, 324, note, 15, "d", soft),
              t(776, 300, line2, 15, "b", pale, "end"), t(776, 324, line3, 15, "d", soft, "end")]
    css = ("@media(prefers-reduced-motion:no-preference){.eye{transform-box:fill-box;transform-origin:center;animation:k 6s infinite}}"
           "@keyframes k{0%,94%,100%{transform:scaleY(1)}97%{transform:scaleY(.08)}}")
    return svg(w, h, "".join(b), f'{P["name"]}. {" ".join(P["role"])}. {head}. {line2}. {line3}.', css)


def inks(theme):
    return ("#17211F", "#55625F", P["theme"]["light"], "#C9D6D3") if theme == "light" else \
           ("#ECF2F0", "#A3B2AE", P["theme"]["accent_on_dark"], "#34423F")


def impact(theme, narrow):
    ink, mute, acc, rule = inks(theme)
    cols = 2 if narrow else 4
    cw = (400 if narrow else 816) / cols
    rows = math.ceil(len(P["impact"]) / cols)
    b = []
    for i, m in enumerate(P["impact"]):
        x, y = (i % cols) * cw + (18 if i % cols else 2), (i // cols) * 124
        if i % cols:
            b.append(f'<path d="M{x-18:g} {y+14} v90" stroke="{rule}"/>')
        b += [t(x, y + 54, m["n"], 50, "s", acc), t(x, y + 80, m["what"], 14, "b", ink), t(x, y + 100, m["where"], 14, "d", mute)]
    return svg(int(cw * cols), rows * 124, "".join(b), "Impact. " + ". ".join(f'{m["n"]} {m["what"]}, {m["where"]}' for m in P["impact"]))


def timeline(theme, narrow):
    ink, mute, acc, rule = inks(theme)
    T = P["timeline"]
    b = []
    if narrow:
        w, step = 400, 92
        h = step * len(T) + 8
        pts = [(34 + 12 * math.sin(i * 1.5), 30 + step * i) for i in range(len(T))]
    else:
        w, h = 816, 312
        n = len(T)
        pts = [(60 + (w - 130) * i / (n - 1), 190 - 60 * (i / (n - 1)) ** 1.3 + 9 * math.sin(i * 1.7)) for i in range(n)]
    d = f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"
    for i in range(len(pts) - 1):  # Catmull-Rom curve through every stop
        p0, p1, p2, p3 = pts[max(i-1, 0)], pts[i], pts[i+1], pts[min(i+2, len(pts)-1)]
        d += " C" + " ".join(f"{v:.1f}" for v in (p1[0]+(p2[0]-p0[0])/6, p1[1]+(p2[1]-p0[1])/6, p2[0]-(p3[0]-p1[0])/6, p2[1]-(p3[1]-p1[1])/6, *p2))
    b.append(f'<path d="{d}" fill="none" stroke="{acc}" stroke-width="3" stroke-dasharray="1 9" stroke-linecap="round"/>')
    for i, (s, (x, y)) in enumerate(zip(T, pts)):
        last = i == len(T) - 1
        b.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{9 if last else 6}" fill="{AMBER if last else acc}"/>')
        if narrow:
            b += [t(72, y - 8, s["when"], 14, "d", mute), t(72, y + 14, s["title"], 21, "s", ink), t(72, y + 34, " ".join(s["text"]), 15, "d", mute)]
        else:
            k = len(s["text"])
            top = y + 48 if i % 2 == 0 else y - 58 - 17 * k
            y1, y2 = (y + 12, y + 30) if i % 2 == 0 else (y - 12, y - 30)
            b.append(f'<path d="M{x:.1f} {y1:.1f} V{y2:.1f}" stroke="{rule}" stroke-width="1.5"/>')
            tx, a = (w - 4, "end") if last else (max(x, 60), "middle")
            b += [t(tx, top, s["when"], 13, "d", mute, a), t(tx, top + 20, s["title"], 19, "s", ink, a)]
            b += [t(tx, top + 38 + 17 * j, l, 13, "d", mute, a) for j, l in enumerate(s["text"])]
    return svg(w, h, "".join(b), "Journey. " + ". ".join(f'{s["when"]}: {s["title"]}, {" ".join(s["text"])}' for s in T))


def quote(theme, narrow):
    ink, mute, acc, rule = inks(theme)
    w, size = (400, 25) if narrow else (816, 38)
    lh = size * 1.2
    b = [t(2, size + lh * i, l, size, "i", ink) for i, l in enumerate(P["quote"])]
    y = size + lh * len(P["quote"])
    b.append(t(2, y + 4, P["quote_by"], 14 if narrow else 15, "d", mute))
    return svg(w, int(y + 18), "".join(b), " ".join(P["quote"]) + " " + P["quote_by"])


def main():
    refresh()
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=-7))).date()  # Arizona
    st = stats(today)
    for theme in ("light", "dark"):
        for narrow in (False, True):
            tag = f'{theme}{"-mobile" if narrow else ""}.svg'
            for name, body in (("hero", hero(theme, narrow, st)), ("impact", impact(theme, narrow)),
                               ("timeline", timeline(theme, narrow)), ("quote", quote(theme, narrow))):
                (ROOT / "assets" / f"{name}-{tag}").write_text(body)
    print(st)


if __name__ == "__main__":
    main()
