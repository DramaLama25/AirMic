"""Build the static GitHub Pages site from the installation guides, without a CMS."""
import argparse
from html import escape
import json
from pathlib import Path
import re
from shutil import copyfile
from languages import COPY

HERE = Path(__file__).resolve().parent
DOCS = HERE.parent / "docs"
ROOT = "https://dramalama25.github.io/AirMic/"
REPO = "https://github.com/DramaLama25/AirMic"
FILES = REPO + "/releases/latest/download/"
GUIDES = DOCS / "install"

def url(lang):
    return ROOT + ("" if lang == "en" else lang + "/")

def direction(lang):
    return "rtl" if lang in ("ar", "ur") else "ltr"

def rich(text):
    """Support only the formatting used in install/*.md. Never include raw HTML."""
    text = escape(text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\x60([^\x60]+)\x60", r"<code>\1</code>", text)
    return re.sub(r"\[([^\]]+)\]\((https://[^\s)]+)\)", r'<a href="\2">\1</a>', text)

def article(lang):
    md = (GUIDES / (lang + ".md")).read_text(encoding="utf-8").splitlines()
    assert md[0].startswith("# ") and any("OpenAI Codex" in line for line in md)
    in_list = False
    output = [f'<h2 id="install">{escape(COPY[lang][3])}</h2>']
    for line in md[1:] + [""]:
        match = re.match(r"^\d+\. (.*)", line)
        if in_list and not match:
            output.append("</ol>")
            in_list = False
        if not line:
            continue
        if match:
            if not in_list:
                output.append("<ol>")
                in_list = True
            output.append("<li>" + rich(match[1]) + "</li>")
        elif line.startswith("## "):
            output.append("<h3>" + rich(line[3:]) + "</h3>")
        else:
            assert not line.startswith(("#", "- ")), line
            output.append("<p>" + rich(line) + "</p>")
    return "\n".join(output)

def icon(paths):
    return ('<svg xmlns="http://www.w3.org/2000/svg" aria-hidden="true" viewBox="0 0 24 24" '
            'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
            'stroke-linejoin="round">' + paths + '</svg>')

GLOBE = icon('<circle cx="12" cy="12" r="10"/><ellipse cx="12" cy="12" rx="4" ry="10"/><path d="M2 12h20"/>')
GIT = icon('<circle cx="6" cy="5" r="3"/><circle cx="6" cy="19" r="3"/><circle cx="18" cy="5" r="3"/><path d="M6 8v8m12-8q0 6-12 6"/>')
DOWNLOAD = icon('<path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/>')

def art(file):
    return (HERE / file).read_text(encoding="utf-8").replace("<svg ", '<svg aria-hidden="true" ', 1)

def page(lang, offline=False):
    language, title, description, guide, get = COPY[lang]
    prefix = "" if lang == "en" else "../"
    menus = []
    for code,(name,*_) in COPY.items():
        here = ' aria-current="page"' if code == lang else ""
        href = "#"+code if offline else prefix + ("./" if code == "en" else code + "/")
        menus.append(f'<a lang="{code}" dir="{direction(code)}" hreflang="{code}" href="{href}"{here}>{name}</a>')
    actions = "".join(
        f'<a class="download" href="{FILES}AirMic.{ext}">{DOWNLOAD}<span>{escape(get)}'
        f'<small>{os} · {ext.upper()}</small></span></a>'
        for ext, os in (("exe","AirMic 1.3 · Windows 11 x64"),("apk","AirMic 1.2 · Android 8+")))
    main = f'''
<header>
<a class="brand" dir="ltr" href="{url(lang)}">{art("brand.svg")}AirMic</a>
<nav>
<details><summary>{GLOBE}{language}</summary><div>{"".join(menus)}</div></details>
<a href="{REPO}" aria-label="GitHub">{GIT} <span>GitHub</span></a>
</nav>
</header>
<main>
<section class="hero">
<div>
<div class="release"><bdi>Windows 1.4-dev · Android 1.2</bdi></div>
<h1>{escape(title)}</h1>
<p>{escape(description)}</p>
<div class="actions">{actions}</div>
</div>{art("signal.svg")}
</section>
<div class="band"><article>{article(lang)}</article></div>
</main>
<footer><span dir="ltr">AirMic · <a href="https://github.com/DramaLama25">DramaLama25</a> · <a href="{REPO}/blob/main/LICENSE">MIT</a></span>
<a href="{FILES}SHA256SUMS.txt">SHA-256</a>
<a href="{REPO}/releases/latest">GitHub Releases ↗</a></footer>'''
    if offline:
        return f'<div id="{lang}" lang="{lang}" dir="{direction(lang)}" class="edition">' + main.replace(' id="install"', '') + '</div>'
    links = "\n".join(f'<link rel="alternate" hreflang="{code}" href="{url(code)}">' for code in COPY)
    schema = {"@context":"https://schema.org", "@type":"SoftwareApplication", "name":"AirMic",
              "operatingSystem":["Windows 11","Android 8+"], "applicationCategory":"MultimediaApplication",
              "description":description, "url":url(lang), "inLanguage":lang,
              "license":REPO + "/blob/main/LICENSE", "isAccessibleForFree":True,
              "downloadUrl":[FILES+"AirMic.exe",FILES+"AirMic.apk"]}
    return f'''<!doctype html>
<html lang="{lang}" dir="{direction(lang)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AirMic · {escape(title)}</title>
<meta name="description" content="{escape(description)}">
<meta name="theme-color" content="#0c1422">
<link rel="canonical" href="{url(lang)}">
{links}
<link rel="alternate" hreflang="x-default" href="{ROOT}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="AirMic">
<meta property="og:title" content="{escape(title)}">
<meta property="og:description" content="{escape(description)}">
<meta property="og:url" content="{url(lang)}">
<meta property="og:image" content="{ROOT}preview.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<link rel="stylesheet" href="{prefix}style.css">
<link rel="icon" href="{prefix}brand.svg" type="image/svg+xml">
<script type="application/ld+json">{json.dumps(schema, ensure_ascii=False)}</script>
</head>
<body>{main}</body>
</html>
'''

def write(file, text):
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8", newline="\n")

def build(offline):
    for lang in COPY:
        dest = DOCS if lang == "en" else DOCS / lang
        write(dest/"index.html", page(lang))
    write(DOCS/".nojekyll", "")
    for name in ("style.css", "brand.svg"):
        copyfile(HERE / name, DOCS / name)
    sitemap = "\n".join(f"  <url><loc>{url(lang)}</loc></url>" for lang in COPY)
    write(DOCS/"sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n'
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + sitemap + "\n</urlset>\n")
    index = ["# AirMic · Installation guides", "",
             "The first column covers the private Windows 1.4-dev USB test with Android 1.2. "
             "The second links to the public Windows 1.3 guides.", "",
             "[Download AirMic 1.3 for Windows and 1.2 for Android](" + REPO + "/releases/latest)",
             "", "| USB test guide · 1.4-dev | Public guide · 1.3 |", "| --- | --- |"]
    for lang,(name,_,_,topic,_) in COPY.items():
        index.append(f"| [{name}]({lang}.md) | [{topic}]({url(lang)}) |")
    write(GUIDES/"README.md", "\n".join(index) + "\n")
    if offline:
        css = (HERE / "style.css").read_text(encoding="utf-8")
        editions = "".join(page(lang, True) for lang in [*list(COPY)[1:], "en"])
        write(offline, '<!doctype html><html lang="en"><meta charset="utf-8">'
              '<meta name="viewport" content="width=device-width, initial-scale=1">'
              '<title>AirMic · Installation</title><style>' + css +
              '.edition{display:none}.edition:target,.edition:last-child{display:block}'
              '.edition:target~.edition:last-child{display:none}</style><body>' + editions + '</body></html>')

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", type=Path, help="optional single-file multilingual guide")
    build(parser.parse_args().offline)
