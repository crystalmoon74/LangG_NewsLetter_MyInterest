"""Generate the public archive and capture its actual cards for Discord."""
import argparse
import json
import re
import shutil
import tempfile
from datetime import date
from html import escape
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

from .models import weekend


LABELS = {"movie": "영화", "musical": "뮤지컬"}
BYLINE = "published by SuJung Moon"


def html_start(title, assets):
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title><meta name="description" content="주말 극장 영화와 서울 뮤지컬 추천 뉴스레터">
<link rel="stylesheet" href="{assets}style.css"></head><body>"""


def signature():
    return f'<p class="signature">{BYLINE}</p>'


def date_label(start, end):
    if start.year == end.year and start.month == end.month:
        return f"{start.year}년 {start.month}월 {start.day}–{end.day}일"
    return f"{start:%Y.%m.%d} – {end:%Y.%m.%d}"


def source_links(entries):
    urls = dict.fromkeys(entry["url"] for entry in entries if entry["url"].startswith("https://"))
    return " · ".join(
        f'<a href="{escape(url, quote=True)}" rel="noopener">{escape(httpx.URL(url).host.removeprefix("www."))}</a>'
        for url in urls
    )


def card(work, poster, index):
    kind = LABELS[work["kind"]]
    prose = work["prose"]
    title = escape(work["title"].removesuffix(" [서울]"))
    photo = (f'<img src="{poster}" alt="{title} 포스터" width="320" height="480">'
             if poster else f'<div class="cover-type" aria-hidden="true"><span>{kind}</span><strong>{title}</strong></div>')
    sessions = "".join(
        f'<li><a href="{escape(item["evidence"]["url"], quote=True)}" rel="noopener">'
        f'<time datetime="{item["day"]}T{item["time"][:5]}+09:00">{date.fromisoformat(item["day"]):%m.%d} {item["time"][:5]}</time>'
        f'<span>{escape(item["venue"])}</span></a></li>'
        for item in sorted(work["sessions"], key=lambda item: (item["day"], item["time"], item["venue"]))
    )
    credit = "감독" if work["kind"] == "movie" else "연출"
    revival = '<span class="revival">재상영</span>' if work.get("revival") else ""
    return f"""<article class="work-card {work['kind']}" id="work-{index}">
<div class="cover">{photo}</div>
<div class="card-main">
<div class="card-category">{kind}{revival}</div>
<h2>{title}</h2>
<p class="crew">{credit} {escape(work['director'])} · 출연 {escape(', '.join(work['cast'][:4]))}</p>
<p>{escape(prose['synopsis'])}</p>
<p class="recommendation"><strong>추천 이유</strong> {escape(prose['recommendation'])}</p>
<ul class="sessions">{sessions}</ul>
<p class="credits">자료 {source_links(work['evidence'])}</p>
{signature()}
</div></article>"""


def tmdb_poster(client, work, assets, index):
    if work["kind"] != "movie":
        return ""
    path = work.get("poster_path")
    if not path or not re.fullmatch(r"/[a-zA-Z0-9]+\.jpg", path):
        return ""
    try:
        response = client.get("https://image.tmdb.org/t/p/w500" + path)
        response.raise_for_status()
        if response.headers.get("content-type", "").startswith("image/jpeg") and len(response.content) <= 2_000_000:
            name = f"poster-{index}.jpg"
            (assets / name).write_bytes(response.content)
            return name
    except httpx.HTTPError:
        pass
    return ""


def work_order(run):
    approved = run["approved"]
    scores = {row["id"]: row["rank"] for row in run["selection_log"] if "rank" in row}
    return sorted(approved.values(), key=lambda work: (work["kind"] != "movie", scores[work["id"]]))


def render_issue(run, docs, channel=None):
    if run["outcome"] != "ready" or not run["approved"]:
        raise ValueError("검수를 통과한 미리보기만 발행할 수 있습니다.")
    issue = date.fromisoformat(run["issue"])
    start, end = weekend(issue)
    final = docs / "editions" / issue.isoformat()
    if final.exists():
        raise FileExistsError(f"{issue} 발행호가 이미 보관되어 있습니다.")
    final.parent.mkdir(parents=True, exist_ok=True)
    works = work_order(run)
    with tempfile.TemporaryDirectory(prefix=".edition-", dir=final.parent) as folder:
        stage = Path(folder)
        with httpx.Client(timeout=10) as client:
            cards = [card(work, tmdb_poster(client, work, stage, i), i)
                     for i, work in enumerate(works, 1)]
        title = date_label(start, end)
        heading = run.get("heading")
        subtitle = f'<p class="edition-title">{escape(heading["title"])}</p>' if heading else ""
        intro = (heading["introduction"] if heading else
                 "공식 일정이 확인된 극장 영화와 서울 뮤지컬을 골랐습니다. 예매 가능 여부는 각 일정에서 확인해 주세요.")
        grouped = []
        for kind, label in (("movie", "극장 영화"), ("musical", "서울 뮤지컬")):
            content = "".join(html for work, html in zip(works, cards) if work["kind"] == kind)
            if content:
                grouped.append(f'<section class="collection"><h2>{label}</h2><div class="grid">{content}</div></section>')
        page = html_start(title + " · 이번 주말", "../../assets/") + f"""
<header class="mast"><a href="../../">이번 주말</a><a href="../../#archive">지난 호</a></header>
<main><div class="issue-head"><p class="eyebrow">WEEKEND EDITION</p><h1>{title}</h1>
{subtitle}<p>{escape(intro)}</p>{signature()}</div>
{''.join(grouped)}</main><footer>영화 데이터와 포스터 출처 <a href="https://www.themoviedb.org/"><img class="tmdb-logo" src="../../assets/tmdb.svg" alt="TMDB"></a>
This product uses the TMDB API but is not endorsed or certified by TMDB.</footer></body></html>"""
        (stage / "index.html").write_text(page, encoding="utf-8")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel=channel)
            try:
                screen = browser.new_page(viewport={"width": 680, "height": 1600}, device_scale_factor=1.5)
                screen.goto((stage / "index.html").resolve().as_uri(), wait_until="load")
                screen.evaluate("document.fonts.ready")
                for i in range(1, len(cards) + 1):
                    screen.locator(f"#work-{i}").screenshot(path=stage / f"card-{i}.png", animations="disabled")
            finally:
                browser.close()
        meta = {"issue": issue.isoformat(), "title": title, "movies": sum(w["kind"] == "movie" for w in works),
                "musicals": sum(w["kind"] == "musical" for w in works), "cards": [
                    {"file": f"card-{i}.png", "title": w["title"].removesuffix(" [서울]"), "kind": w["kind"]}
                    for i, w in enumerate(works, 1)
                ]}
        if heading:
            meta["heading"] = heading
        (stage / "issue.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        # Move the completed edition into the visible archive in one operation.
        shutil.move(str(stage), final)


def render_archive(docs):
    issues = [json.loads(path.read_text(encoding="utf-8"))
              for path in sorted((docs / "editions").glob("*/issue.json"), reverse=True)]
    lead = issues[0] if issues else None
    entries = "".join(
        f'<li><a href="editions/{item["issue"]}/"><span>{escape(item["title"])}</span>'
        f'<small>영화 {item["movies"]}편 · 뮤지컬 {item["musicals"]}편</small><span aria-hidden="true">↗</span></a></li>'
        for item in issues
    )
    featured = ""
    if lead:
        issue = lead["issue"]
        cards = lead["cards"]
        tiles = "".join(
            f'<li><a href="editions/{issue}/#work-{i}"><img src="editions/{issue}/{entry["file"]}" alt="" loading="lazy">'
            f'<span>{escape(entry["title"])}</span></a></li>'
            for i, entry in enumerate(cards, 1)
        )
        featured = f"""<section class="featured"><div class="section-title"><div><p class="eyebrow">LATEST EDITION</p>
<h2>{escape(lead['title'])}</h2></div><a class="button" href="editions/{issue}/">이번 호 읽기 <span aria-hidden="true">↗</span></a></div>
<ul class="tiles">{tiles}</ul></section>"""
    page = html_start("이번 주말, 영화와 뮤지컬", "assets/") + f"""
<header class="mast"><a href="./">이번 주말</a><a href="#archive">지난 호</a></header>
<main><section class="hero"><p class="eyebrow">매주 월요일 오전 7시 · 한국 시간</p>
<h1>이번 주말,<br>영화와 뮤지컬</h1><p>극장 영화와 서울 뮤지컬을 고르고, 관람 일정과 추천 이유를 한눈에.</p>
{signature()}</section>{featured}<section id="archive" class="archive"><h2>지난 호</h2>
<ul>{entries}</ul></section></main><footer><a href="https://www.themoviedb.org/">TMDB</a> · KOBIS · KOPIS</footer></body></html>"""
    file = docs / "index.html"
    temp = docs / ".index.html.tmp"
    temp.write_text(page, encoding="utf-8")
    temp.replace(file)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path)
    parser.add_argument("--docs", type=Path, default=Path("docs"))
    parser.add_argument("--browser-channel")
    args = parser.parse_args()
    if args.run:
        render_issue(json.loads(args.run.read_text(encoding="utf-8")), args.docs, args.browser_channel)
    render_archive(args.docs)


if __name__ == "__main__":
    main()
