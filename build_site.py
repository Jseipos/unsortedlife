#!/usr/bin/env python3
"""Build The Unsorted Life link page: site/index.html from site/products.json.

Usage: python3 build_site.py <site_dir> [<photos_inbox_dir>]
Photos, in order of preference:
  1. an inbox file whose name ends in _a (or _a2, _a3) before the extension, e.g.
     "crate_a.HEIC", "dawn powerwash_a.jpg": an affiliate product shot. It is matched to
     the product whose "match" words appear in the file name. First match wins.
  2. the item's explicit "photo" file name in products.json (older mapping).
Converted copies land in <site_dir>/img/<slug>.jpg (Pillow, with pillow-heif for HEIC).
No photo, no card (Jessica, Dec 27 2026): an item without a usable photo stays in products.json but is left off
the page, and the build prints its name.
Files without the _a suffix are filler/b-roll for the shorts pipeline and are ignored here.

Layout (Jessica, Dec 28 2026): a Home / Shop toggle, like a link-in-bio page.
  Home: site.featured (a swipe row, one pick per topic: short, topic, caption, btn), site.home_spots (picture tiles
        that open a list: list, optional photo_of) and site.videos (shorts that are already posted: title, short, btn).
  Shop: every list as one compact row under its section. A list with a "cover" and an "amazon_list" is a row that
        opens the whole list on Amazon; any list with photo items is a row that opens that list on the page.
  Each list opens as its own view (photo left, note right). Old links keep working: #organization, #puppy, #gifts,
  #her-list, #start-here, list slugs such as #bathroom, and item slugs such as #crate all land on the right view.
  site.lead_section goes first in Shop, and site.lead_list goes first inside its section.
  Phone first; from 820px wide the page opens up: four across on Home, two columns in Shop and in a list. Without JavaScript everything shows on one long page.
"""
import json, os, re, sys, html

site_dir = sys.argv[1]
inbox = sys.argv[2] if len(sys.argv) > 2 else None
data = json.load(open(os.path.join(site_dir, "products.json")))
# optional seasonal lead: site.lead_section (a section slug) goes first in the tabs and above "Start here"
_lead = data["site"].get("lead_section")
if _lead:
    data["sections"].sort(key=lambda sec: 0 if sec["slug"] == _lead else 1)
img_dir = os.path.join(site_dir, "img")
os.makedirs(img_dir, exist_ok=True)

def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]

AFFILIATE_SUFFIX = re.compile(r"_a\d*$", re.I)   # crate_a.HEIC, crate_a2.jpg

def affiliate_photos():
    """Inbox files whose stem ends in _a (optionally _a2, _a3): product shots for the link page."""
    if not inbox or not os.path.isdir(inbox):
        return []
    out = []
    for f in sorted(os.listdir(inbox)):
        stem, ext = os.path.splitext(f)
        if ext.lower() in (".jpg", ".jpeg", ".png", ".heic") and AFFILIATE_SUFFIX.search(stem):
            out.append(f)
    return out

AFF = affiliate_photos()

def find_affiliate_photo(item):
    """First _a photo whose name contains one of the item's match words (or its first name word)."""
    if "match" in item and not item["match"]:
        return None  # explicit empty match: never auto-pick a photo (gift list items)
    words = [w.lower() for w in item.get("match", [])] or [item["name"].split()[0].lower()]
    for f in AFF:
        stem = AFFILIATE_SUFFIX.sub("", os.path.splitext(f)[0]).lower().replace("-", " ").replace("_", " ")
        if any(w in stem for w in words):
            return f
    return None

def ensure_photo(item):
    name = find_affiliate_photo(item) or item.get("photo") or ""
    if not name:
        return None
    out = os.path.join(img_dir, slug(name) + ".jpg")
    if os.path.exists(out):
        return "img/" + os.path.basename(out)
    if not inbox:
        return None
    src = os.path.join(inbox, name)
    if not os.path.exists(src):
        return None
    try:
        from PIL import Image, ImageOps
        try:
            import pillow_heif  # noqa
            pillow_heif.register_heif_opener()
        except Exception:
            pass
        im = Image.open(src)
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((900, 900))
        im.save(out, "JPEG", quality=82, optimize=True)
        return "img/" + os.path.basename(out)
    except Exception as e:
        sys.stderr.write(f"skip {name}: {e}\n")
        return None

s = data["site"]
E = html.escape
AD = 'rel="nofollow sponsored noopener" target="_blank"'

# ---------- gather what is ready to show (No photo, no card) ----------
hidden = []          # items left off the page because there is no photo or link yet
by_short = {}        # item short/name (lower) -> (item, list)
buckets = []         # every list that has at least one ready item: dict(id, title, intro, groups, count, sec)

def cover_of(lst):
    return ensure_photo({"photo": lst["cover"], "match": []}) if lst.get("cover") else None

for sec in data["sections"]:
    for lst in sec["lists"]:
        ready = []
        for it in lst["items"]:
            if it.get("url") and ensure_photo(it):
                ready.append(it)
            else:
                hidden.append((lst["slug"], it.get("short") or it["name"]))
        is_amazon_list = bool(lst.get("amazon_list") and cover_of(lst))
        lst["_amazon_row"] = is_amazon_list
        if lst.get("limit"):
            ready = ready[:lst["limit"]]   # wish lists show only the first N cards; the rest stay on the Amazon list
        if not ready:
            lst["_bucket"] = None
            continue
        groups = []   # adjacent items that share one photo (a collage) become one card with one button per product
        for it in ready:
            photo = ensure_photo(it)
            if groups and groups[-1][0] == photo:
                groups[-1][1].append(it)
            else:
                groups.append([photo, [it]])
            by_short[(it.get("short") or it["name"]).lower()] = (it, lst)
            by_short.setdefault(it["name"].lower(), (it, lst))
        b = {
            "id": lst["slug"] + ("-photos" if is_amazon_list else ""),
            "title": (lst.get("photo_title") or lst["title"]) if is_amazon_list else lst["title"],
            "intro": "" if is_amazon_list else lst.get("intro", ""),
            "groups": groups, "count": len(ready), "sec": sec["slug"], "list": lst,
        }
        lst["_bucket"] = b
        buckets.append(b)

bucket_by_list = {b["list"]["slug"]: b for b in buckets}

def find_item(short):
    return by_short.get((short or "").lower())

def things(n):
    return "1 thing" if n == 1 else f"{n} things"

def bucket_photo(b, photo_of=None):
    if photo_of:
        hit = find_item(photo_of)
        if hit and hit[1] is b["list"]:
            return ensure_photo(hit[0])
    return b["groups"][0][0]

CHEV = '<svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 3l5 5-5 5"></path></svg>'
OUT = '<svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 3h7v7"></path><path d="M13 3L4 12"></path></svg>'
BACK = '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 3L5 8l5 5"></path></svg>'
PLAY = '<span class="play" aria-hidden="true"><svg width="14" height="14" viewBox="0 0 14 14"><path d="M3 1.5v11l9-5.5z" fill="currentColor"></path></svg></span>'

CSS = """
:root{--bg:#f4ebdd;--bg2:#e6eadb;--ink:#5a5147;--muted:#5f574d;--card:#fbf6ee;--line:#e3d6c3;--track:#eadfcd;--accent:#278e8c;--accent-deep:#1f7472;--accent-2:#a9b99b;--blush:#d9a6a0;--accent-ink:#ffffff;--shadow:0 6px 18px rgba(90,81,71,.10)}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#2a2622;--bg2:#333a30;--ink:#f4ebdd;--muted:#c9bdae;--card:#34302b;--line:#4a443d;--track:#3b3630;--accent:#5fbdba;--accent-deep:#5fbdba;--accent-2:#a9b99b;--blush:#d9a6a0;--accent-ink:#1e1b18;--shadow:0 6px 18px rgba(0,0,0,.35)}}
:root[data-theme="dark"]{--bg:#2a2622;--bg2:#333a30;--ink:#f4ebdd;--muted:#c9bdae;--card:#34302b;--line:#4a443d;--track:#3b3630;--accent:#5fbdba;--accent-deep:#5fbdba;--accent-2:#a9b99b;--blush:#d9a6a0;--accent-ink:#1e1b18;--shadow:0 6px 18px rgba(0,0,0,.35)}
*{box-sizing:border-box}
html{scroll-behavior:auto}
body{margin:0;background:var(--bg);background-image:radial-gradient(circle at 20% 0%,var(--bg2),transparent 55%),radial-gradient(circle at 100% 30%,var(--bg2),transparent 40%);color:var(--ink);font:16px/1.5 "Nunito",-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
a{color:var(--accent-deep)}
button{font:inherit;cursor:pointer}
.wrap{max-width:520px;margin:0 auto;padding:28px 16px 40px;display:flex;flex-direction:column;gap:22px}
.hero{display:flex;flex-direction:column;align-items:center;gap:10px;text-align:center}
.avatar{width:96px;height:96px;border-radius:50%;object-fit:cover;border:3px solid var(--card);box-shadow:var(--shadow)}
h1{font-family:"Playfair Display",Georgia,serif;font-style:italic;font-weight:600;font-size:32px;line-height:1.15;margin:0;color:var(--accent-deep)}
.tag{margin:0;font-size:15px;max-width:340px}
.social{display:flex;flex-wrap:wrap;justify-content:center;gap:5px}
.social a{display:inline-flex;align-items:center;min-height:44px;padding:0 10px;border-radius:999px;border:1.5px solid var(--line);background:var(--card);color:var(--ink);font-size:13px;font-weight:700;text-decoration:none}
.social a:hover{border-color:var(--accent-deep);color:var(--accent-deep)}
.disc{margin:0;font-size:12.5px;line-height:1.45;color:var(--muted);background:var(--card);border:1px dashed var(--line);border-radius:12px;padding:8px 12px;text-align:left}
.mini{display:none;flex-direction:column;gap:8px}
.mini .brand{font-family:"Playfair Display",Georgia,serif;font-style:italic;font-weight:600;font-size:22px;line-height:1.2;color:var(--accent-deep);text-align:center;text-decoration:none}
.toggle{display:none;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;background:var(--track);border-radius:999px;padding:5px}
.toggle button{min-height:44px;border:0;border-radius:999px;font-size:15px;font-weight:700;background:transparent;color:var(--ink)}
.toggle button[aria-pressed="true"]{background:var(--accent-deep);color:var(--accent-ink);box-shadow:0 3px 10px rgba(39,142,140,.25)}
main{display:flex;flex-direction:column;gap:26px}
.view{display:flex;flex-direction:column;gap:26px}
section{display:flex;flex-direction:column;gap:10px;scroll-margin-top:12px}
h2{font-family:"Playfair Display",Georgia,serif;font-weight:600;font-size:24px;line-height:1.2;margin:0}
.sub{margin:2px 0 0;font-size:14px;color:var(--muted)}
.headrow{display:flex;align-items:baseline;justify-content:space-between;gap:12px}
.hint{font-size:13px;color:var(--muted);white-space:nowrap}
.swipe{display:flex;gap:12px;overflow-x:auto;scroll-snap-type:x mandatory;margin:0 -16px;padding:2px 16px 10px;scrollbar-width:none}
.swipe::-webkit-scrollbar{display:none}
.pick{flex:0 0 156px;scroll-snap-align:start}
.pick,.vid,.tile,.card,.rowlink{background:var(--card);border:1px solid var(--line);box-shadow:var(--shadow)}
.pick,.vid{border-radius:16px;overflow:hidden;display:flex;flex-direction:column}
.pick img,.tile img{width:100%;aspect-ratio:1/1;object-fit:cover;display:block;background:var(--line)}
.vid .shot{position:relative;display:block;line-height:0}
.vid img{width:100%;aspect-ratio:4/5;object-fit:cover;display:block;background:var(--line)}
.play{position:absolute;left:10px;bottom:10px;width:34px;height:34px;border-radius:50%;background:var(--card);color:var(--accent-deep);display:flex;align-items:center;justify-content:center}
.pbody{padding:10px;display:flex;flex-direction:column;gap:6px;flex:1}
.topic{font-size:12px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:var(--accent-deep)}
.cap{font-size:14px;font-weight:700;line-height:1.3;flex:1}
.btn{display:flex;align-items:center;justify-content:center;min-height:44px;border-radius:999px;background:var(--accent-deep);color:var(--accent-ink);font-size:13.5px;line-height:1.25;font-weight:700;text-decoration:none;text-align:center;padding:4px 12px}
.btn:hover{filter:brightness(1.07)}
.btn.alt{background:var(--card);color:var(--accent-deep);border:1.5px solid var(--accent-deep);min-height:48px;font-size:15px}
.grid2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.tile{border-radius:16px;overflow:hidden;display:flex;flex-direction:column;text-decoration:none;color:var(--ink)}
.tile .tbody{padding:10px 12px 12px;display:flex;flex-direction:column;gap:2px}
.tile .tname{font-family:"Playfair Display",Georgia,serif;font-style:italic;font-weight:600;font-size:17px;line-height:1.2;color:var(--accent-deep)}
.count{font-size:13px;color:var(--muted)}
.shop{gap:22px}
.shop h2{font-size:21px;margin-bottom:2px}
.shop section{gap:8px}
.rowlink{min-height:72px;padding:8px 12px 8px 8px;border-radius:18px;display:grid;grid-template-columns:56px minmax(0,1fr) 20px;gap:12px;align-items:center;text-decoration:none;color:var(--ink);box-shadow:0 4px 12px rgba(90,81,71,.08);scroll-margin-top:12px}
.rowlink img{width:56px;height:56px;border-radius:12px;object-fit:cover;display:block;background:var(--line)}
.rowlink .rname{display:block;font-size:15px;font-weight:700;line-height:1.3}
.rowlink svg{color:var(--accent-deep)}
.rowlink:hover,.tile:hover{border-color:var(--accent-deep)}
.bucket{gap:14px}
.bucket h2{font-size:28px;line-height:1.15}
.bucket .sub{font-size:15px;margin-top:4px}
.back{align-self:flex-start;min-height:44px;padding:0 16px 0 12px;border-radius:999px;border:1.5px solid var(--accent-deep);background:var(--card);color:var(--accent-deep);font-size:15px;font-weight:700;display:inline-flex;align-items:center;gap:6px;text-decoration:none}
.back.end{align-self:center;padding:0 18px}
.card{border-radius:16px;padding:12px;display:grid;grid-template-columns:104px minmax(0,1fr);gap:12px;align-items:start;scroll-margin-top:12px}
.card>a{display:block;line-height:0}
.card img{width:104px;height:104px;object-fit:cover;border-radius:12px;display:block;background:var(--line)}
.rows{display:flex;flex-direction:column;gap:14px}
.row{display:flex;flex-direction:column;gap:6px;scroll-margin-top:12px}
.name{font-size:15px;font-weight:700;line-height:1.3}
.note{font-size:14px;line-height:1.45;color:var(--muted)}
footer{font-size:12.5px;line-height:1.5;color:var(--muted);text-align:center;padding-top:6px}
@media (min-width:820px){
.wrap{max-width:1040px;padding:36px 28px 56px;gap:28px}
h1{font-size:40px}
.tag{font-size:17px;max-width:600px}
.disc{max-width:720px}
.toggle{width:100%;max-width:440px;align-self:center}
.mini{align-items:center}
main,.view{gap:34px}
h2{font-size:28px}
.swipe{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;overflow:visible;margin:0;padding:0}
.pick{flex:none}
.hint{display:none}
.grid2{grid-template-columns:repeat(4,minmax(0,1fr));gap:16px}
.cap{font-size:15px}
.btn.alt{align-self:center;padding:4px 32px}
.shop section{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px 16px}
.shop section h2{grid-column:1/-1;font-size:24px}
.bucket{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;align-items:start}
.bucket>.back,.bucket>div{grid-column:1/-1}
.bucket>.back{justify-self:start}
.bucket>.back.end{justify-self:center}
.bucket h2{font-size:34px}
.js .view.bucket.on{display:grid}
}
.js .toggle{display:grid}
.js .view{display:none}
.js .view.on{display:flex}
.js .only-nojs{display:none}
.js body.in-bucket .hero,.js body.in-bucket .toggle{display:none}
.js body.in-bucket .mini{display:flex}
"""

JS = """
(function(){
  var views=[].slice.call(document.querySelectorAll('.view'));
  var tabs=[].slice.call(document.querySelectorAll('.toggle button'));
  var lastTab='home';
  function show(id){
    var bucket=false;
    views.forEach(function(v){
      var on=(v.id===id); v.classList.toggle('on',on);
      if(on&&v.classList.contains('bucket')) bucket=true;
    });
    if(!bucket) lastTab=(id==='shop'?'shop':'home');
    document.body.classList.toggle('in-bucket',bucket);
    tabs.forEach(function(t){ t.setAttribute('aria-pressed', t.getAttribute('data-tab')===lastTab ? 'true':'false'); });
    [].forEach.call(document.querySelectorAll('.back'),function(a){ a.setAttribute('href','#'+lastTab); });
  }
  function route(){
    var h=decodeURIComponent((location.hash||'').slice(1)), el=h?document.getElementById(h):null, view='home', target=null;
    if(el){
      var v=el.closest('.view');
      if(v){ view=v.id; if(el!==v) target=el; }
    }
    show(view);
    if(target){ target.scrollIntoView(); } else { window.scrollTo(0,0); }
  }
  tabs.forEach(function(t){ t.addEventListener('click',function(){ location.hash='#'+t.getAttribute('data-tab'); }); });
  window.addEventListener('hashchange',route);
  route();
})();
"""

p = []
avatar = ensure_photo({"photo": s["avatar"], "match": []}) if s.get("avatar") else None
short_disc = ". ".join(s["disclosure"].split(". ")[:2]).rstrip(".") + "."
p.append(f"""<!doctype html>
<html lang="en" class="no-js">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(s['title'])}: what I actually use</title>
<meta name="description" content="{E(s['tagline'])}">
<meta name="p:domain_verify" content="be38e078cec140b060eb7cad3dee5145"/>
<script>document.documentElement.className='js'</script>
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,600;1,600&family=Nunito:wght@400;600;700&display=swap" rel="stylesheet">
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
<header class="hero">
{f'<img class="avatar" src="{avatar}" alt="{E(s["title"])}">' if avatar else ''}<h1>{E(s['title'])}</h1>
<p class="tag">{E(s['tagline'])}</p>
<nav class="social" aria-label="Find me elsewhere">{''.join(f'<a href="{E(l["url"])}" rel="noopener">{E(l["label"])}</a>' for l in s['links'])}</nav>
<p class="disc">{E(s['disclosure'])}</p>
</header>
<div class="mini"><a class="brand" href="#home">{E(s['title'])}</a><p class="disc">{E(short_disc)}</p></div>
<div class="toggle" role="group" aria-label="Show"><button type="button" data-tab="home" aria-pressed="true">Home</button><button type="button" data-tab="shop" aria-pressed="false">Shop</button></div>
<main>
<div class="view on" id="home">
""")

# ---------- Home: featured swipe row ----------
feat = []
if s.get("featured"):
    for f in s["featured"]:
        hit = find_item(f.get("short"))
        if hit:
            feat.append((hit[0], f))
        else:
            sys.stderr.write(f"featured: no ready item called {f.get('short')!r}\n")
else:   # older data: items flagged "featured": 1..n
    flagged = sorted([hit[0] for hit in {id(v[0]): v for v in by_short.values()}.values() if hit[0].get("featured")], key=lambda i: i["featured"])
    feat = [(it, {}) for it in flagged]
if feat:
    p.append(f'<section id="start-here"><div class="headrow"><h2>{E(s.get("featured_title") or s.get("start_here", "Featured"))}</h2><span class="hint">Swipe for more</span></div><div class="swipe">')
    for it, f in feat:
        label = f.get("btn") or it.get("short") or it["name"]
        topic = f'<div class="topic">{E(f["topic"])}</div>' if f.get("topic") else ""
        p.append(f'<article class="pick"><img src="{ensure_photo(it)}" alt="{E(it["name"])}, my own photo"><div class="pbody">{topic}'
                 f'<div class="cap">{E(f.get("caption") or it["name"])}</div>'
                 f'<a class="btn" href="{E(it["url"])}" {AD}>{E(label)} on Amazon #ad</a></div></article>')
    p.append('</div></section>')

# ---------- Home: a few picture tiles ----------
spots = [(bucket_by_list.get(sp.get("list")), sp) for sp in s.get("home_spots", [])]
spots = [(b, sp) for b, sp in spots if b]
if spots:
    p.append(f'<section><div><h2>{E(s.get("home_spots_title", "Pick a spot"))}</h2>' + (f'<p class="sub">{E(s["home_spots_intro"])}</p>' if s.get("home_spots_intro") else "") + '</div><div class="grid2">')
    for b, sp in spots:
        p.append(f'<a class="tile" href="#{b["id"]}"><img src="{bucket_photo(b, sp.get("photo_of"))}" alt="" loading="lazy"><span class="tbody"><span class="tname">{E(b["title"])}</span><span class="count">{things(b["count"])}</span></span></a>')
    p.append('</div><a class="btn alt" href="#shop">See everything in Shop</a></section>')

# ---------- Home: as seen in my videos ----------
vids = []
for v in s.get("videos", []):
    hit = find_item(v.get("short"))
    if hit:
        vids.append((hit[0], v))
    else:
        sys.stderr.write(f"videos: no ready item called {v.get('short')!r}\n")
if vids:
    p.append(f'<section><div><h2>{E(s.get("videos_title", "As seen in my videos"))}</h2>' + (f'<p class="sub">{E(s["videos_intro"])}</p>' if s.get("videos_intro") else "") + '</div><div class="grid2">')
    for it, v in vids:
        label = v.get("btn") or it.get("short") or it["name"]
        p.append(f'<article class="vid"><a class="shot" href="{E(it["url"])}" {AD} aria-label="{E(it["name"])} on Amazon"><img src="{ensure_photo(it)}" alt="{E(it["name"])}, my own photo" loading="lazy">{PLAY}</a>'
                 f'<div class="pbody"><div class="cap">{E(v["title"])}</div><a class="btn" href="{E(it["url"])}" {AD}>{E(label)} on Amazon #ad</a></div></article>')
    p.append('</div></section>')
p.append('</div>\n')

# ---------- Shop: every list as one compact row ----------
p.append('<div class="view shop" id="shop">')
for sec in data["sections"]:
    rows = []
    for lst in sorted(sec["lists"], key=lambda l: 0 if l["slug"] == s.get("lead_list") else 1):   # site.lead_list goes first in its section
        b = lst.get("_bucket")
        if lst.get("_amazon_row"):
            u, ti = E(lst["amazon_list"]), E(lst["title"])
            rows.append(f'<a class="rowlink" id="{lst["slug"]}" href="{u}" {AD}><img src="{cover_of(lst)}" alt="" loading="lazy"><span><span class="rname">{ti}</span><span class="count">Whole list on Amazon #ad</span></span>{OUT}</a>')
        if b:
            rows.append(f'<a class="rowlink" href="#{b["id"]}"><img src="{bucket_photo(b, lst.get("tile_photo_of"))}" alt="" loading="lazy"><span><span class="rname">{E(b["title"])}</span><span class="count">{things(b["count"])}</span></span>{CHEV}</a>')
    if rows:
        p.append(f'<section id="{sec["slug"]}"><h2>{E(sec["title"])}</h2>' + "".join(rows) + '</section>')
p.append('</div>\n')

# ---------- one view per bucket ----------
for b in buckets:
    p.append(f'<section class="view bucket" id="{b["id"]}"><a class="back" href="#shop">{BACK}All lists</a><div><h2>{E(b["title"])}</h2>' + (f'<p class="sub">{E(b["intro"])}</p>' if b["intro"] else "") + '</div>')
    for photo, items in b["groups"]:
        alt = ", ".join(i.get("short") or i["name"] for i in items)
        single = len(items) == 1
        rows = "".join(
            f'<div class="row" id="{slug(i.get("short") or i["name"])}"><div class="name">{E(i["name"])}</div><div class="note">{E(i["note"])}</div>'
            f'<a class="btn" href="{E(i["url"])}" {AD}>{"See it" if single else E(i.get("short") or i["name"])} on Amazon #ad</a></div>'
            for i in items)
        p.append(f'<article class="card"><a href="{E(items[0]["url"])}" {AD} aria-label="{E(alt)} on Amazon"><img src="{photo}" alt="{E(alt)}, my own photo" loading="lazy"></a><div class="rows">{rows}</div></article>')
    p.append(f'<a class="back end" href="#shop">Back to all lists</a></section>\n')

p.append(f"""</main>
<footer>No prices on purpose: Amazon's change daily. Photos are my own house. {E(s['disclosure'].split('.')[0])}.</footer>
</div>
<script>{JS}</script>
</body>
</html>
""")

open(os.path.join(site_dir, "index.html"), "w").write("".join(p))
print("wrote", os.path.join(site_dir, "index.html"))
if hidden:
    print("left off the page (no photo or no link yet):")
    for l, n in hidden: print("  ", l, "|", n)
