"""Draws the profile. Edit profile.json, then run: python build.py
Standard library only. In GitHub Actions it also refreshes contributions,
commit counts and visitor snacks before drawing."""
import base64, datetime as dt, json, math, os, pathlib, re, textwrap, urllib.request
from html import escape

ROOT = pathlib.Path(__file__).parent
P = json.loads((ROOT / "profile.json").read_text())
DATA = ROOT / "data"
INK, MUTE, TEAL, LEAF, AMBER, RULE = "#17211F", "#55625F", "#0F5C5C", "#3E9C8C", "#F2B632", "#DCE5E2"
SNACKS = ("moth", "berry", "mouse")
REWARDS = [(1, "wakes up"), (3, "gets a scarf"), (7, "gets a camera"), (30, "gets a golden branch")]


# ---------- live data ----------
def load(name):
    return json.loads((DATA / name).read_text())


def save(name, obj):
    (DATA / name).write_text(json.dumps(obj, indent=1) + "\n")


def api(path, body=None):
    req = urllib.request.Request(
        "https://api.github.com" + path, json.dumps(body).encode() if body else None,
        {"Authorization": "bearer " + os.environ["GITHUB_TOKEN"], "User-Agent": P["login"]})
    return json.load(urllib.request.urlopen(req, timeout=30))


def refresh(today):
    if not os.environ.get("GITHUB_TOKEN"):
        return
    repos = [p["repo"] for p in P["projects"] if p["repo"]]
    parts = "".join(f'r{i}:repository(owner:$l,name:{json.dumps(r)}){{defaultBranchRef{{target{{... on Commit{{history{{totalCount}}}}}}}}}}'
                    for i, r in enumerate(repos))
    res = api("/graphql", {"query": "query($l:String!){user(login:$l){contributionsCollection{contributionCalendar"
                           "{weeks{contributionDays{date contributionCount}}}}}" + parts + "}",
                           "variables": {"l": P["login"]}})
    if not (res.get("data") or {}).get("user"):
        raise SystemExit(res.get("errors"))
    weeks = res["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    save("activity.json", {"days": {d["date"]: d["contributionCount"] for w in weeks
                                    for d in w["contributionDays"] if d["contributionCount"]}})
    counts = load("repos.json")
    for i, r in enumerate(repos):
        node = res["data"].get(f"r{i}")
        if node and node["defaultBranchRef"]:
            counts[r] = node["defaultBranchRef"]["target"]["history"]["totalCount"]
    save("repos.json", counts)
    # Visitors feed the owl by opening an issue titled "owl: moth", "owl: berry" or "owl: mouse".
    # Only those exact titles are read, and one snack per visitor per day counts.
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        return
    snacks, done = load("snacks.json"), []
    for issue in reversed(api(f"/repos/{repo}/issues?state=open&per_page=100")):
        m = re.fullmatch(r"owl: (moth|berry|mouse)", issue["title"].strip().lower())
        login = issue["user"]["login"]
        if not m or "pull_request" in issue or not re.fullmatch(r"[A-Za-z0-9-]{1,39}", login):
            continue
        done.append(str(issue["number"]))
        if any(v["who"] == login and v["day"] == str(today) for v in snacks["visits"]):
            continue
        snacks["total"] += 1
        snacks["visits"] = (snacks["visits"] + [{"who": login, "snack": m[1], "day": str(today)}])[-60:]
    save("snacks.json", snacks)
    if os.environ.get("DONE_FILE"):
        pathlib.Path(os.environ["DONE_FILE"]).write_text("\n".join(done) + "\n" if done else "")


def stats(today):
    start, one = today - dt.timedelta(days=363), dt.timedelta(days=1)
    days = {dt.date.fromisoformat(k): v for k, v in load("activity.json")["days"].items()}
    days = {k: v for k, v in days.items() if start <= k <= today}
    longest = run = 0
    weeks = [0] * 52
    for i in range(364):
        n = days.get(start + one * i, 0)
        weeks[i // 7] += n
        run = run + 1 if n else 0
        longest = max(longest, run)
    d = today if days.get(today) else today - one  # a streak ends only after a full missed day
    current = 0
    while days.get(d):
        current += 1
        d -= one
    return dict(weeks=weeks, longest=longest, current=current, total=sum(days.values()))


# ---------- drawing helpers ----------
def font(name, family, weight, style="normal"):
    b = base64.b64encode((ROOT / "fonts" / f"{name}.woff2").read_bytes()).decode()
    return (f"@font-face{{font-family:{family};font-weight:{weight};font-style:{style};"
            f"src:url(data:font/woff2;base64,{b})}}")


FONTS = {"s": font("serif", "S", 600), "i": font("serif-italic", "S", 500, "italic"),
         "d": font("sans", "D", 400), "b": font("sans-bold", "D", 600)}
RULES = {"s": ".s{font-family:S,Georgia,serif;font-weight:600}", "i": ".i{font-family:S,Georgia,serif;font-style:italic;font-weight:500}",
         "d": ".d{font-family:D,Arial,sans-serif}", "b": ".b{font-family:D,Arial,sans-serif;font-weight:600}"}


def t(x, y, s, size, cls="d", fill=INK, anchor="start"):
    return f'<text x="{x:g}" y="{y:g}" class="{cls}" font-size="{size:g}" fill="{fill}" text-anchor="{anchor}">{escape(str(s))}</text>'


def svg(w, h, body, label, motion=""):
    """White card. All movement sits behind prefers-reduced-motion; the still image is complete without it."""
    used = [k for k in FONTS if f'class="{k}"' in body]
    css = "".join(FONTS[k] + RULES[k] for k in used)
    if motion:
        css += "@media(prefers-reduced-motion:no-preference){" + motion + "}"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
            f'aria-label="{escape(label, quote=True)}"><style>{css}</style>'
            f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="10" fill="#fff" stroke="{RULE}"/>{body}</svg>')


def plural(n, word):
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def pop(x, y, inner, cls="", style="", extra=""):
    """Place at (x, y); the inner group can then animate around its own origin."""
    return f'<g transform="translate({x:.1f} {y:.1f}){extra}"><g class="{cls}" style="{style}">{inner}</g></g>'


# ---------- owl ----------
def snack(kind):
    if kind == "berry":
        return ('<path d="M0 -8 C2 -14 6 -15 9 -15" fill="none" stroke="#6B7F3A" stroke-width="2"/>'
                '<circle cx="-4" cy="0" r="6.5" fill="#B3364B"/><circle cx="5" cy="1" r="6.5" fill="#CF4A60"/><circle cx="3" cy="-2" r="1.6" fill="#fff"/>')
    if kind == "mouse":
        return ('<path d="M11 4 C20 6 20 -4 27 -1" fill="none" stroke="#8E8A86" stroke-width="2" stroke-linecap="round"/>'
                '<path d="M-15 5 C-12 -7 8 -10 13 5Z" fill="#A9A4A0"/><circle cx="-4" cy="-5" r="4.5" fill="#C7BFBA"/><circle cx="-10" cy="0" r="1.4" fill="#17211F"/>')
    return ('<g class="wing"><path d="M0 0 C-4 -14 -18 -14 -15 -4 C-13 2 -6 3 0 0Z" fill="#C9B79A"/><path d="M0 0 C4 -14 18 -14 15 -4 C13 2 6 3 0 0Z" fill="#C9B79A"/>'
            '<path d="M0 0 C-3 7 -11 9 -9 3Z M0 0 C3 7 11 9 9 3Z" fill="#B59F7C"/></g><path d="M0 -6 V7" stroke="#6E5B40" stroke-width="3" stroke-linecap="round"/>')


def custom_owl():
    for name, mime in (("owl.svg", "svg+xml"), ("owl.png", "png")):
        f = ROOT / "art" / name
        if f.exists():
            return f"data:image/{mime};base64," + base64.b64encode(f.read_bytes()).decode()


def owl(streak=1, cap=False, art=None):
    """Feet at (0, 0), about 125 tall. What it wears depends on the streak and the timeline."""
    if art:
        return f'<image href="{art}" x="-66" y="-126" width="132" height="132" preserveAspectRatio="xMidYMax meet"/>'
    g = ['<path d="M-13 -8 L-9 30 L0 24 L9 30 L13 -8Z" fill="#C9B79A"/>',
         '<g class="breathe"><path d="M-41 -70 C-46 -28 -28 2 0 2 C28 2 46 -28 41 -70 C40 -98 -40 -98 -41 -70Z" fill="#EADFCB"/>']
    for row, xs in ((-40, (-12, 0, 12)), (-28, (-6, 6)), (-16, (0,))):
        g += [f'<path d="M{a-4} {row} q4 6 8 0" fill="none" stroke="#B59F7C" stroke-width="2.4" stroke-linecap="round"/>' for a in xs]
    g += ['<path class="lw" d="M-41 -72 C-56 -40 -44 -10 -20 -2 C-24 -26 -26 -48 -41 -72Z" fill="#B59F7C"/>',
          '<path class="rw" d="M41 -72 C56 -40 44 -10 20 -2 C24 -26 26 -48 41 -72Z" fill="#B59F7C"/></g>']
    if streak >= 7:
        g.append(f'<path d="M-30 -56 L-10 -30 M30 -56 L10 -30" stroke="{INK}" stroke-width="2.5"/><rect x="-15" y="-34" width="30" height="20" rx="4" fill="{INK}"/>'
                 f'<circle cy="-24" r="7.5" fill="#fff"/><circle cy="-24" r="5" fill="{LEAF}"/><rect x="-6" y="-38" width="12" height="5" rx="1.5" fill="{INK}"/>')
    g.append('<g class="head"><path d="M-42 -76 C-44 -100 -46 -110 -40 -120 C-30 -108 -16 -106 0 -106 C16 -106 30 -108 40 -120 C46 -110 44 -100 42 -76 C40 -54 16 -48 0 -52 C-16 -48 -40 -54 -42 -76Z" fill="#B59F7C"/>'
             '<circle cx="-18" cy="-78" r="20" fill="#FBF6EC"/><circle cx="18" cy="-78" r="20" fill="#FBF6EC"/>')
    for ex in (-18, 18):
        if streak:
            g.append(f'<g class="eye"><circle cx="{ex}" cy="-78" r="12.5" fill="{AMBER}"/><g class="look"><circle cx="{ex}" cy="-78" r="6.5" fill="#1B1B1B"/><circle cx="{ex+2.5}" cy="-81" r="2" fill="#fff"/></g></g>')
        else:
            g.append(f'<path d="M{ex-10} -78 q10 9 20 0" fill="none" stroke="#3A2F20" stroke-width="3" stroke-linecap="round"/>')
    g.append('<path d="M-5 -70 L5 -70 L0 -58Z" fill="#D98E1F"/>')
    if cap:
        g.append(f'<path d="M-24 -108 V-98 C-12 -91 12 -91 24 -98 V-108Z" fill="#0B4545"/><path d="M0 -128 L44 -113 L0 -99 L-44 -113Z" fill="{TEAL}"/>'
                 f'<g class="tassel"><path d="M0 -113 L34 -108 V-91" fill="none" stroke="{AMBER}" stroke-width="2.5"/><circle cx="34" cy="-89" r="3.6" fill="{AMBER}"/></g>')
    g.append("</g>")
    if streak >= 3:
        g.append(f'<path d="M-36 -58 C-18 -42 18 -42 36 -58 L34 -46 C18 -32 -18 -32 -34 -46Z" fill="{TEAL}"/><path d="M16 -42 L30 -45 L34 -18 L20 -16Z" fill="{TEAL}"/><path d="M20 -24 L33 -26" stroke="{AMBER}" stroke-width="3"/>')
    for fx in (-11, 11):
        g.append(f'<path d="M{fx-6} 0 v6 M{fx} 0 v8 M{fx+6} 0 v6" stroke="#D98E1F" stroke-width="4" stroke-linecap="round"/>')
    if not streak:
        g += [f'<g class="zz" style="animation-delay:{i*1.1}s">{t(44+5*i, -100-15*i, "z", 18+6*i, "i", MUTE)}</g>' for i in range(3)]
    return "".join(g)


OWL_MOTION = (
    ".breathe,.head{transform-origin:0 0;animation:br 4s ease-in-out infinite}.head{animation:hd 16s ease-in-out infinite;transform-origin:0 -60px}"
    ".eye{transform-origin:0 -78px;animation:bl 5.3s infinite}.look{animation:lk 16s ease-in-out infinite}"
    ".lw{transform-origin:-41px -70px;animation:lw 16s infinite}.rw{transform-origin:41px -70px;animation:rw 16s infinite}"
    ".tassel{transform-origin:0 -113px;animation:ts 4s ease-in-out infinite}.zz{animation:zz 3.3s infinite}"
    "@keyframes br{50%{transform:scale(1.015,1.02)}}@keyframes hd{0%,20%,100%{transform:none}30%,48%{transform:rotate(-7deg)}60%,78%{transform:rotate(6deg)}}"
    "@keyframes bl{0%,94%,100%{transform:none}97%{transform:scaleY(.06)}}@keyframes lk{0%,100%{transform:translate(-5px,1px)}25%{transform:translate(-5px,-4px)}50%{transform:translate(-4px,3px)}75%{transform:translate(-5px,-2px)}}"
    "@keyframes lw{0%,84%,92%,100%{transform:none}86%,90%{transform:rotate(42deg)}88%{transform:rotate(14deg)}}@keyframes rw{0%,84%,92%,100%{transform:none}86%,90%{transform:rotate(-42deg)}88%{transform:rotate(-14deg)}}"
    "@keyframes ts{50%{transform:rotate(5deg)}}@keyframes zz{0%{opacity:0;transform:translate(-4px,6px)}40%{opacity:1}100%{opacity:0;transform:translate(6px,-12px)}}")


# ---------- header ----------
def hero(narrow, st, cap, last_snack):
    w, h = (400, 478) if narrow else (816, 372)
    x0, x1, yb = (24, 262, 326) if narrow else (40, 606, 254)
    ox, sc = (330, 1.0) if narrow else (704, 1.36)
    gold = st["current"] >= 30
    if narrow:
        b = [t(24, 70, P["name"], 46, "s", TEAL)] + [t(24, 108 + 26 * i, l, 20, "d", MUTE) for i, l in enumerate(P["role"])]
    else:
        b = [t(38, 86, P["name"], 68, "s", TEAL)] + [t(40, 124 + 28 * i, l, 22, "d", MUTE) for i, l in enumerate(P["role"])]
    b.append(f'<path d="M1 {yb+5} C{w*.25:g} {yb-5} {w*.5:g} {yb+6} {w-1} {yb-4} V{yb+10} C{w*.5:g} {yb+13} {w*.25:g} {yb+2} 1 {yb+9}Z" fill="{"#D9A21B" if gold else "#8A6B47"}"/>')
    top = max(st["weeks"]) or 1
    for i, n in enumerate(st["weeks"]):
        x, up = x0 + (x1 - x0) * i / 51, -1 if i % 2 else 1
        if not n:
            b.append(f'<circle cx="{x:.1f}" cy="{yb+7-4*x/w:.1f}" r="1.3" fill="#fff"/>')
            continue
        L = (14 + 30 * math.sqrt(n / top)) * (0.8 if narrow else 1)
        k = L * .34
        shape = (f'<path d="M0 0 C{k:.1f} {-L*.3:.1f} {k:.1f} {-L*.7:.1f} 0 {-L:.1f} C{-k:.1f} {-L*.7:.1f} {-k:.1f} {-L*.3:.1f} 0 0Z" fill="{AMBER if gold else (TEAL if i == 51 else LEAF)}"/>'
                 f'<path d="M0 -2 V{-L*.75:.1f}" stroke="#fff" stroke-opacity=".5"/>')
        b.append(pop(x, yb + 7 - 4 * x / w + up * 2, f'<g class="sway" style="animation-delay:-{i*.37%5:.2f}s">{shape}</g>', "leaf", f"animation-delay:{.2+i*.035:.2f}s", f" rotate({152 if up > 0 else 28})"))
    b.append(pop(ox, yb - 6, owl(st["current"], cap, custom_owl()), "", "", f" scale({sc})"))
    on_branch = last_snack == "mouse"
    sx, sy = (ox - 100 * sc, yb - 8) if on_branch else (ox - 92 * sc, yb - 96 * sc)
    b.append(pop(sx, sy, snack(last_snack), "run" if on_branch else "fly"))
    cur = st["current"]
    head = f'{plural(cur, "day")} on watch' if cur else "The owl is asleep"
    nxt = next(((d, r) for d, r in REWARDS if d > cur), None)
    if nxt and cur:
        hint = f"{plural(nxt[0] - cur, 'more day')} and it {nxt[1]}."
    else:
        hint = "One commit wakes it up." if nxt else "Every reward earned."
    frac = cur / nxt[0] if nxt else 1
    y, bw = (394, 352) if narrow else (314, 300)
    X = 24 if narrow else 40
    b += [t(X, y, head, 24, "s", INK), f'<rect x="{X}" y="{y+12}" width="{bw}" height="7" rx="3.5" fill="#E8EFED"/>',
          f'<rect class="bar" x="{X}" y="{y+12}" width="{max(bw*frac, 7):.1f}" height="7" rx="3.5" fill="{AMBER}"/>', t(X, y + 39, hint, 15, "d", MUTE)]
    l2, l3 = f'Longest streak: {plural(st["longest"], "day")}', f'{st["total"]:,} contributions in the last 12 months'
    if narrow:
        b.append(t(X, y + 63, f'{l3}.', 15, "d", MUTE))
    else:
        b += [t(776, 314, l2, 15, "b", INK, "end"), t(776, 333, l3, 15, "d", MUTE, "end"), t(776, 353, "Each leaf is a week with commits.", 15, "d", MUTE, "end")]
    motion = OWL_MOTION + (
        ".leaf{animation:gr .7s cubic-bezier(.3,1.5,.6,1) backwards}.sway{animation:sw 5s ease-in-out infinite}.bar{transform-box:fill-box;transform-origin:left;animation:ba 1.6s ease-out .6s backwards}"
        ".wing{animation:wg .28s ease-in-out infinite alternate}.fly{animation:fl 16s ease-in-out infinite}.run{animation:rn 16s ease-in-out infinite}"
        "@keyframes gr{from{transform:scale(0)}}@keyframes sw{50%{transform:rotate(7deg)}}@keyframes ba{from{transform:scaleX(0)}}@keyframes wg{to{transform:scaleX(.45)}}"
        "@keyframes fl{0%,100%{transform:none}15%{transform:translate(-22px,-14px) rotate(-12deg)}30%{transform:translate(8px,-20px) rotate(10deg)}50%{transform:translate(-14px,18px) rotate(-8deg)}65%{transform:translate(6px,8px)}80%{transform:translate(-26px,-4px) rotate(8deg)}}"
        "@keyframes rn{0%,40%,100%{transform:none}55%,75%{transform:translate(-60px,1px)}}")
    return svg(w, h, "".join(b), f'{P["name"]}. {" ".join(P["role"])}. {head}. {hint} {l2}. {l3}.', motion)


# ---------- impact ----------
def tile(m, x, y, w, h, big):
    b, pad = [], 24 if big else 20
    size = 72 if big else 46
    b += [t(x + pad - 2, y + (72 if big else 52), m["n"], size, "s", TEAL), t(x + pad, y + (98 if big else 76), m["what"], 15, "b"), t(x + pad, y + (118 if big else 95), m["where"], 13.5, "d", MUTE)]
    if m["draw"] == "dots":
        n = int(m["n"].replace(",", ""))
        ax, ay, aw, ah = (x + pad, y + 138, w - 2 * pad, h - 160) if big else (x + 218, y + 22, w - 240, h - 44)
        step = math.sqrt(aw * ah / n)
        cols = max(1, int(aw / step))
        while math.ceil(n / cols) * aw / cols > ah + .1:
            cols += 1
        step = aw / cols
        for c in range(cols):
            col = "".join(f'<circle cx="{ax+step*(c+.5):.1f}" cy="{ay+step*(r+.5):.1f}" r="{step*.34:.2f}"/>' for r in range(math.ceil(n / cols)) if r * cols + c < n)
            b.append(f'<g class="dot" fill="{LEAF}" style="animation-delay:{c*4/cols:.2f}s">{col}</g>')
    elif m["draw"] == "flow":
        n, ly = int(m["n"]), y + h - 24
        a, z = x + pad + 6, x + w - pad - 6
        b.append(f'<path d="M{a:g} {ly:g} H{z:g}" stroke="{RULE}" stroke-width="2"/>')
        for i in range(n):
            b.append(pop(a + (z - a) * i / (n - 1), ly, f'<circle r="6" fill="{TEAL}"/>', "step", f"animation-delay:{i*.4:.1f}s"))
    else:
        bw, ly = w - 2 * pad, y + h - 34
        keep = 1 - int(m["n"].rstrip("%")) / 100
        b += [f'<rect x="{x+pad}" y="{ly:g}" width="{bw:g}" height="7" rx="3.5" fill="{RULE}"/>',
              f'<g transform="translate({x+pad} {ly+12:g})"><rect class="cut" width="{bw*keep:g}" height="7" rx="3.5" fill="{TEAL}" style="--full:{1/keep:.3f}"/></g>']
    return "".join(b)


def impact(narrow):
    if narrow:
        w, h, R = 400, 550, [(0, 0, 400, 270), (0, 270, 400, 130), (0, 400, 200, 150), (200, 400, 200, 150)]
        lines = "M0 270 H400 M0 400 H400 M200 400 V550"
    else:
        w, h, R = 816, 300, [(0, 0, 400, 300), (400, 0, 416, 146), (400, 146, 208, 154), (608, 146, 208, 154)]
        lines = "M400 0 V300 M400 146 H816 M608 146 V300"
    b = f'<path d="{lines}" stroke="{RULE}"/>' + "".join(tile(m, *r, i == 0) for i, (m, r) in enumerate(zip(P["impact"], R)))
    motion = (".dot{animation:dt 6s infinite}.step{animation:st 4s infinite}.cut{transform-origin:left;animation:ct 6s ease-in-out infinite}"
              f"@keyframes dt{{0%,14%,100%{{fill:{LEAF}}}5%{{fill:{AMBER}}}}}@keyframes st{{0%,20%,100%{{transform:none;fill:{TEAL}}}8%{{transform:scale(1.6)}}}}"
              "@keyframes ct{0%,12%{transform:scaleX(var(--full))}35%,100%{transform:none}}")
    return svg(w, h, b, "Impact. " + ". ".join(f'{m["n"]} {m["what"]}, {m["where"].rstrip(".")}' for m in P["impact"]), motion)


# ---------- project cards ----------
def scene(kind):
    """112 x 92 drawing per project, origin at its top left."""
    if kind == "deceptiforge":  # one file among many is bait
        g = []
        for i in range(12):
            x, y = (i % 4) * 28, (i // 4) * 32
            g.append(f'<path d="M{x} {y} h13 l6 6 v19 h-19Z" fill="{AMBER if i == 6 else "#E3ECEA"}"/>')
        g.append(f'<g transform="translate(66 46)"><circle class="ping" r="10" fill="none" stroke="#C8452F" stroke-width="2.5"/></g>'
                 f'<g transform="translate(66 46)"><path class="cursor" d="M0 0 L0 19 L5 14.5 L9 23 L13 21 L9 13 L16 13Z" fill="{INK}" stroke="#fff" stroke-width="1.5"/></g>')
        return "".join(g)
    if kind == "vaulttls":  # client, locked channel, server
        return (f'<path d="M22 46 H90" stroke="{RULE}" stroke-width="14" stroke-linecap="round"/>'
                + "".join(f'<circle class="pkt" cx="28" cy="46" r="3.6" fill="{LEAF}" style="animation-delay:-{i*.75:.2f}s;opacity:{0 if i else 1}"/>' for i in range(4))
                + f'<circle cx="14" cy="46" r="14" fill="{TEAL}"/><path d="M8 43 h12 v9 h-12Z M10 43 v-2 a4 4 0 0 1 8 0 v2" fill="#fff" stroke="#fff" stroke-width="1.4"/>'
                f'<rect x="84" y="24" width="28" height="44" rx="4" fill="{TEAL}"/><path d="M90 34 h16 M90 44 h16 M90 54 h16" stroke="#fff" stroke-width="2.5"/>')
    if kind == "talentrush":  # a question, an answer, a sharper question
        return (f'<path class="q1" d="M4 2 h62 a4 4 0 0 1 4 4 v14 a4 4 0 0 1 -4 4 h-52 l-8 7 v-7 h-2 a4 4 0 0 1 -4 -4 v-14 a4 4 0 0 1 4 -4Z" fill="#E3ECEA"/>'
                f'<g class="q2"><rect x="36" y="34" width="76" height="24" rx="4" fill="{TEAL}"/>'
                + "".join(f'<rect class="wave" x="{44+i*7}" y="{46-a}" width="3.4" height="{2*a}" rx="1.7" fill="#fff" style="animation-delay:-{i*.13:.2f}s"/>' for i, a in enumerate((3, 6, 8, 5, 7, 9, 4, 6, 3)))
                + f'</g><rect class="q3" x="0" y="68" width="88" height="22" rx="4" fill="{AMBER}"/>')
    return (f'<rect x="8" width="96" height="92" rx="4" fill="#EEF4F2"/><path d="M36 38 C36 12 76 12 76 38 C76 62 64 74 56 74 C48 74 36 62 36 38Z" fill="#C9DDD8"/>'
            f'<circle cx="48" cy="38" r="3" fill="{INK}"/><circle cx="64" cy="38" r="3" fill="{INK}"/><path d="M49 56 q7 5 14 0" fill="none" stroke="{INK}" stroke-width="2" stroke-linecap="round"/>'
            f'<g class="fake" opacity="0"><path d="M57 30 h22 v18 h-22Z" fill="#C9DDD8"/><circle cx="69" cy="41" r="3" fill="{INK}"/><path d="M60 52 h20 M54 26 h24" stroke="#C8452F" stroke-width="2"/></g>'
            f'<g class="scan"><rect x="4" y="44" width="104" height="3" rx="1.5" fill="{AMBER}"/></g>')


CARD_MOTION = {
    "deceptiforge": ".ping{animation:pg 6s infinite;opacity:0}.cursor{animation:cu 6s ease-in-out infinite}@keyframes pg{0%,48%{opacity:0;transform:none}52%{opacity:1}78%,100%{opacity:0;transform:scale(3)}}@keyframes cu{0%{transform:translate(40px,34px)}20%{transform:translate(-34px,20px)}46%,72%{transform:none}100%{transform:translate(40px,34px)}}",
    "vaulttls": ".pkt{animation:pk 3s linear infinite}@keyframes pk{0%{transform:none;opacity:0}15%,85%{opacity:1}100%{transform:translateX(54px);opacity:0}}",
    "talentrush": ".wave{transform-box:fill-box;transform-origin:center;animation:wv .7s ease-in-out infinite alternate}.q1,.q2,.q3{animation:q 8s infinite backwards}.q2{animation-name:qq}.q3{animation-name:qqq}@keyframes wv{to{transform:scaleY(.4)}}@keyframes q{0%{opacity:0}6%,95%{opacity:1}100%{opacity:0}}@keyframes qq{0%,16%{opacity:0}22%,95%{opacity:1}100%{opacity:0}}@keyframes qqq{0%,50%{opacity:0}56%,95%{opacity:1}100%{opacity:0}}",
    "deepfake": ".scan{animation:sc 6s ease-in-out infinite}.fake{animation:fk 6s infinite}@keyframes sc{0%,100%{transform:translateY(-42px)}50%{transform:translateY(42px)}}@keyframes fk{0%,28%,62%,100%{opacity:0}32%,58%{opacity:1;transform:translateX(2px)}45%{transform:translateX(-2px)}}"}


def card(p, commits):
    foot = f'{plural(commits, "commit")}. Open the code' if p["repo"] else "Private code"
    b = [t(22, 44, p["title"], 26, "s", INK)] + [t(22, 70 + 19 * i, l, 14, "d", INK) for i, l in enumerate(p["text"])]
    b += [t(22, 121, p["tech"], 12.5, "d", MUTE), t(22, 148, foot, 13, "b", TEAL if p["repo"] else MUTE),
          f'<g transform="translate(276 38)">{scene(p["id"])}</g>']
    return svg(404, 168, "".join(b), f'{p["title"]}. {" ".join(p["text"])} {p["tech"]}. {foot}.', CARD_MOTION[p["id"]])


# ---------- timeline ----------
def curve(pts, n=14):
    """Catmull-Rom through pts, returned as sampled points."""
    out = []
    for i in range(len(pts) - 1):
        p0, p1, p2, p3 = pts[max(i-1, 0)], pts[i], pts[i+1], pts[min(i+2, len(pts)-1)]
        for k in range(n):
            u = k / n
            out.append(tuple(.5 * (2*p1[a] + (p2[a]-p0[a])*u + (2*p0[a]-5*p1[a]+4*p2[a]-p3[a])*u*u + (3*p1[a]-p0[a]-3*p2[a]+p3[a])*u**3) for a in (0, 1)))
    return out + [pts[-1]]


def timeline(narrow, today):
    T = P["timeline"]
    month = today.strftime("%Y-%m")
    now = max(i for i, s in enumerate(T) if s["date"] and s["date"] <= month)
    if narrow:
        w, step = 400, 92
        h = step * len(T) + 36
        pts = stops = [(48 + 14 * math.sin(i * 1.5), 66 + step * i) for i in range(len(T))]
        path = curve(pts)
        idx = [i * 14 for i in range(len(T))]
    else:
        per = math.ceil(len(T) / 2)
        w, h = 816, 372
        gap = 620 / (per - 1)
        stops = [(84 + gap * i, 72 + 10 * math.sin(i * 1.9)) for i in range(per)]
        stops += [(84 + gap * (per - 1 - i), 242 + 10 * math.sin(i * 1.9)) for i in range(len(T) - per)]
        path = curve(stops[:per])[:-1]
        x0, y0, x1, y1 = *stops[per-1], *stops[per]
        path += [tuple((1-u)**3*a + 3*(1-u)**2*u*c + 3*(1-u)*u*u*d + u**3*e for a, c, d, e in ((x0, x0+98, x1+98, x1), (y0, y0-6, y1+10, y1))) for u in [k/14 for k in range(14)]]
        path += curve(stops[per:])
        idx = [i * 14 for i in range(len(T))]
    d = lambda ps: "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in ps)
    past, future = path[:idx[now]+1], path[idx[now]:]
    length = sum(math.dist(a, b) for a, b in zip(past, past[1:]))
    b = [f'<path d="{d(future)}" fill="none" stroke="#B9C8C4" stroke-width="3" stroke-dasharray="1 9" stroke-linecap="round"/>',
         f'<path class="trail" d="{d(past)}" fill="none" stroke="{TEAL}" stroke-width="3" stroke-linecap="round"/>']
    fly = 55  # percent of the loop spent flying, the rest is a pause
    for i, (s, (x, y)) in enumerate(zip(T, stops)):
        done = i <= now
        when = dt.date.fromisoformat(s["date"] + "-01").strftime("%b %Y") if s["date"] else "Open to work"
        dot = f'<circle r="7" fill="{TEAL if done else "#fff"}" stroke="{TEAL if done else "#8FA5A0"}" stroke-width="2.5"/>'
        delay = f"animation-delay:{16*fly/100*idx[i]/max(idx[now],1):.2f}s" if done else ""
        b.append(pop(x, y, dot, "stop" if done else "", delay))
        if narrow:
            b += [t(92, y - 14, when, 13.5, "d", MUTE), t(92, y + 8, s["title"], 21, "s"), t(92, y + 28, " ".join(s["text"]), 14.5, "d", MUTE)]
        else:
            ly = (72 if y < 170 else 242) + 38
            b += [t(x, ly, when, 13, "d", MUTE, "middle"), t(x, ly + 21, s["title"], 19, "s", INK, "middle")] + [t(x, ly + 40 + 17 * j, l, 13, "d", MUTE, "middle") for j, l in enumerate(s["text"])]
    ex, ey = path[idx[now]]
    keys = "".join(f"{fly*k/(len(past)-1):.2f}%{{transform:translate({px-ex:.1f}px,{py-ey-(12*math.sin(k/14*math.pi)**2):.1f}px)}}" for k, (px, py) in enumerate(past))
    b.append(f'<g transform="translate({ex:.1f} {ey-8:.1f})"><g class="trip"><g transform="scale(.36)">{owl(1, any(s.get("wear") == "cap" for s in T[:now+1]), custom_owl())}</g></g></g>')
    motion = (f".trail{{stroke-dasharray:{length:.0f};animation:tr 16s linear infinite}}.trip{{animation:tp 16s linear infinite}}.stop{{animation:sp 16s infinite}}"
              f"@keyframes tr{{0%{{stroke-dashoffset:{length:.0f}}}{fly}%,100%{{stroke-dashoffset:0}}}}@keyframes tp{{{keys}100%{{transform:none}}}}"
              "@keyframes sp{0%,8%,100%{transform:none}2%{transform:scale(1.7)}}"
              ".lw{transform-origin:-41px -70px;animation:l2 16s infinite}.rw{transform-origin:41px -70px;animation:r2 16s infinite}"
              + "".join(f"@keyframes {n}2{{" + "".join(f"{k*2.2:.1f}%{{transform:rotate({s*(70 if k%2 else 15)}deg)}}" for k in range(26)) + "57%,100%{transform:none}}" for n, s in (("l", 1), ("r", -1))))
    return svg(w, h, "".join(b), "Journey. " + ". ".join(f'{s["date"] or "Next"}: {s["title"]}, {" ".join(s["text"])}' for s in T), motion)


# ---------- quote, snacks ----------
def quote(narrow, today):
    q = P["quotes"][today.toordinal() % len(P["quotes"])]
    w, size, wrap = (400, 26, 27) if narrow else (816, 36, 42)
    lines = textwrap.wrap(q, wrap)
    while len(textwrap.wrap(q, wrap - 1)) == len(lines):  # even out the line lengths
        wrap -= 1
        lines = textwrap.wrap(q, wrap)
    lh, px, top = size * 1.25, 38 if narrow else 64, 50 if narrow else 62
    b = [t(px, top + size * .8 + lh * i, l, size, "i") for i, l in enumerate(lines)]
    y = top + lh * len(lines) + 22
    b.append(t(px, y, P["quote_by"], 13.5 if narrow else 15, "d", MUTE))
    h = int(y + 42)
    m, L = 20, 26
    for sx, sy, x, yy in ((1, 1, m, m), (-1, 1, w-m, m), (1, -1, m, h-m), (-1, -1, w-m, h-m)):
        b.append(f'<g transform="translate({x} {yy}) scale({sx} {sy})"><path class="focus" d="M0 {L} V0 H{L}" fill="none" stroke="{TEAL}" stroke-width="3"/></g>')
    b.append(f'<circle class="rec" cx="{w-m-16}" cy="{m+16}" r="5" fill="#C8452F"/>')
    return svg(w, h, "".join(b), f'{q} {P["quote_by"]}', ".focus{animation:fo 7s ease-in-out infinite}.rec{animation:rc 1.8s infinite}@keyframes fo{0%,40%,100%{transform:none}10%{transform:translate(9px,9px)}20%{transform:translate(4px,4px)}}@keyframes rc{50%{opacity:.15}}")


def snack_button(kind):
    motion = {"moth": ".wing{animation:wg .28s ease-in-out infinite alternate}@keyframes wg{to{transform:scaleX(.45)}}",
              "berry": ".bob{transform-origin:0 -15px;animation:bo 2.4s ease-in-out infinite}@keyframes bo{0%,100%{transform:rotate(-9deg)}50%{transform:rotate(9deg)}}",
              "mouse": ".bob{animation:bo 3s ease-in-out infinite}@keyframes bo{0%,60%,100%{transform:none}70%,90%{transform:translateX(-5px)}80%{transform:translateX(-3px)}}"}[kind]
    return svg(182, 60, pop(36, 32, snack(kind), "bob") + t(76, 36, f"Give a {kind}", 14, "b", TEAL), f"Give the owl a {kind}", motion)


def readme(st, snacks):
    f = ROOT / "README.md"
    s = f.read_text()
    links = " &nbsp;&nbsp; ".join(f"[{k}]({v})" for k, v in P["links"].items() if v)
    n = snacks["total"]
    last = snacks["visits"][-1] if n else None
    fed = f'{plural(n, "snack")} so far. The last one was a {last["snack"]} from [{last["who"]}](https://github.com/{last["who"]}).' if n else "No snacks yet. Be the first."
    for name, text in (("links", links), ("snacks", fed)):
        s = re.sub(rf"(<!-- {name} -->\n).*?(\n<!-- /{name} -->)", lambda m: m[1] + text + m[2], s, flags=re.S)
    f.write_text(s)


def main():
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=-7))).date()  # Arizona
    refresh(today)
    st, snacks, commits = stats(today), load("snacks.json"), load("repos.json")
    cap = any(s.get("wear") == "cap" and s["date"] and s["date"] <= today.strftime("%Y-%m") for s in P["timeline"])
    last = snacks["visits"][-1]["snack"] if snacks["visits"] else "moth"
    out = {}
    for narrow in (False, True):
        tag = "-mobile" if narrow else ""
        out |= {f"hero{tag}": hero(narrow, st, cap, last), f"impact{tag}": impact(narrow),
                f"timeline{tag}": timeline(narrow, today), f"quote{tag}": quote(narrow, today)}
    out |= {f'project-{p["id"]}': card(p, commits.get(p["repo"], 0)) for p in P["projects"]}
    out |= {f"snack-{k}": snack_button(k) for k in SNACKS}
    (ROOT / "assets").mkdir(exist_ok=True)
    for name, body in out.items():
        (ROOT / "assets" / f"{name}.svg").write_text(body)
    readme(st, snacks)
    print({k: v for k, v in st.items() if k != "weeks"}, snacks["total"])


if __name__ == "__main__":
    main()
