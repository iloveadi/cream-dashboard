#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
크림 통합 관제 대시보드 — 실시간 데이터 수집기
=================================================
각 채널의 공개 피드(RSS/Atom/WP REST/사이트맵)와 HTTP 상태를 실제로 조회해
같은 폴더의 data.json 을 생성/갱신한다.

사용법
    python3 update.py                 # data.json 갱신
    python3 update.py --out other.json
    python3 update.py --quiet         # 요약 표만 출력
    python3 update.py --timeout 15

의존성: requests (표준 라이브러리 외)
"""

from __future__ import annotations

import argparse
import concurrent.futures as futures
import html
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import unquote

try:
    import requests
except ImportError:  # pragma: no cover
    sys.stderr.write("requests 가 필요합니다:  pip install requests\n")
    raise

KST = timezone(timedelta(hours=9))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
HEADERS = {
    "User-Agent": UA,
    "Accept": "application/xml,application/json,text/html;q=0.9,*/*;q=0.8",
    "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
}

OK, WARN, ERROR = "ok", "warn", "error"


# --------------------------------------------------------------------------
# 채널 정의 — 담당자 / 플랫폼 / 운영 메모
# --------------------------------------------------------------------------
CHANNELS = [
    # ---------------- 크림 관리 6곳 ----------------
    dict(id="sajagu", name="사자구닷컴", owner="크림", platform="티스토리",
         url="https://sajagu.com", kind="tistory",
         feed="https://sajagu.com/rss", sitemap="https://sajagu.com/sitemap.xml",
         memo="애드센스 심사중 · 매거진 홈 개편 완료"),
    dict(id="119pecha", name="119폐차", owner="크림", platform="티스토리",
         url="https://119pecha.tistory.com", kind="tistory",
         feed="https://119pecha.tistory.com/rss",
         sitemap="https://119pecha.tistory.com/sitemap.xml",
         memo="크림 직접 운영"),
    dict(id="pechaboss", name="폐차대장 (폐차보스)", owner="크림", platform="블로그스팟",
         url="https://pechaboss.blogspot.com", kind="blogger",
         feed="https://pechaboss.blogspot.com/feeds/posts/default?alt=json&max-results=20",
         memo="폐차대장 · 블로그스팟"),
    dict(id="desktoolsrun", name="데스크툴즈 블로그", owner="크림", platform="블로그스팟",
         url="https://desktoolsrun.blogspot.com", kind="blogger",
         feed="https://desktoolsrun.blogspot.com/feeds/posts/default?alt=json&max-results=20",
         memo="desktools.run 연동 블로그"),
    dict(id="paperjoy", name="PaperJoy Printables", owner="크림", platform="블로그스팟",
         url="https://paperjoy-printables.blogspot.com", kind="blogger",
         feed="https://paperjoy-printables.blogspot.com/feeds/posts/default?alt=json&max-results=20",
         memo="10~14호 한국어 전환 완료 · 1~9호 올스탑"),
    dict(id="pechamarket_wp", name="폐차마켓 워드프레스", owner="크림", platform="워드프레스",
         url="https://pechamarket.co.kr", kind="wordpress",
         feed="https://pechamarket.co.kr/wp-json/wp/v2/posts?per_page=10",
         memo="pechamarket.co.kr · 폐차마켓 브랜드"),

    # ---------------- 콩(@gimung35) 전담 10곳 ----------------
    dict(id="samhansigwigam", name="삼한시귀감 선독", owner="콩", platform="블로그스팟",
         url="https://samhansigwigam.blogspot.com", kind="blogger",
         feed="https://samhansigwigam.blogspot.com/feeds/posts/default?alt=json&max-results=20",
         memo="12-01 09:00 「잡흥 其八」 예약 1편"),
    dict(id="saryo", name="사료의 뒤편", owner="콩", platform="블로그스팟",
         url="https://saryo-dwipyeon.blogspot.com", kind="blogger",
         feed="https://saryo-dwipyeon.blogspot.com/feeds/posts/default?alt=json&max-results=20",
         memo="콩 전담 · 사료(史料) 아카이브"),
    dict(id="baengnyeon", name="종이 위의 백년", owner="콩", platform="블로그스팟",
         url="https://baengnyeon.blogspot.com", kind="blogger",
         feed="https://baengnyeon.blogspot.com/feeds/posts/default?alt=json&max-results=20",
         memo="콩 전담 · 근현대 기록"),
    dict(id="hanjeom", name="한 점의 시선", owner="콩", platform="블로그스팟",
         url="https://hanjeom-siseon.blogspot.com", kind="blogger",
         feed="https://hanjeom-siseon.blogspot.com/feeds/posts/default?alt=json&max-results=20",
         memo="콩 전담 · 미술 감상"),
    dict(id="jido", name="지도 위의 이름", owner="콩", platform="블로그스팟",
         url="https://jido-name.blogspot.com", kind="blogger",
         feed="https://jido-name.blogspot.com/feeds/posts/default?alt=json&max-results=20",
         memo="콩 전담 · 땅이름 기행"),
    dict(id="butkkeut", name="붓끝의 안부", owner="콩", platform="블로그스팟",
         url="https://butkkeut-anbu.blogspot.com", kind="blogger",
         feed="https://butkkeut-anbu.blogspot.com/feeds/posts/default?alt=json&max-results=20",
         memo="콩 전담 · 한문 고전 원문과 독음"),
    dict(id="bueok", name="부엌의 오래된 기록", owner="콩", platform="블로그스팟",
         url="https://bueok-records.blogspot.com", kind="blogger",
         feed="https://bueok-records.blogspot.com/feeds/posts/default?alt=json&max-results=20",
         memo="콩 전담 · 고조리서 식문화 아카이브 (11-29 개설)"),
    dict(id="stone", name="돌에 새긴 문장", owner="콩", platform="블로그스팟",
         url="https://stone-sentences.blogspot.com", kind="blogger",
         feed="https://stone-sentences.blogspot.com/feeds/posts/default?alt=json&max-results=20",
         memo="콩 전담 · 금석문 아카이브 (신설)"),
    dict(id="yakbang", name="약방의 오래된 기록", owner="콩", platform="블로그스팟",
         url="https://yakbang-records.blogspot.com", kind="blogger",
         feed="https://yakbang-records.blogspot.com/feeds/posts/default?alt=json&max-results=20",
         memo="콩 전담 · 의서·약방 아카이브 (신설)"),
    dict(id="cartpick", name="카트픽", owner="콩", platform="티스토리",
         url="https://cartpick.tistory.com", kind="tistory",
         feed="https://cartpick.tistory.com/rss",
         sitemap="https://cartpick.tistory.com/sitemap.xml",
         memo="쿠팡파트너스 · 이미지 가공 금지 규칙"),

    # ---------------- 웅님 직접 / 웹툴 / SNS ----------------
    dict(id="desktools", name="desktools.run", owner="웅님", platform="웹앱",
         url="https://desktools.run", kind="site",
         memo="GA4 10/31~11/27 활성 39명 · 평균 6분28초 · 이벤트 540건 · 애드센스 재심사 대기"),
    dict(id="pechamarket_com", name="pechamarket.com", owner="웅님", platform="웹앱",
         url="https://pechamarket.com", kind="site",
         memo="신규 구축중"),
    dict(id="harunori", name="하루놀이", owner="웅님", platform="네이버",
         url="https://blog.naver.com/mind-archive", kind="naver",
         blog_id="mind-archive",
         memo="374편+ · 웅님 직접 게시 (네이버는 직접만)"),
    dict(id="clpecha", name="폐차마켓 네이버", owner="웅님", platform="네이버",
         url="https://blog.naver.com/clpecha", kind="naver",
         blog_id="clpecha",
         memo="웅님 직접 게시 · 쇼츠 연동"),
    dict(id="kay", name="케이의 다락방", owner="웅님", platform="블로그스팟",
         url="https://kay-darakbang.blogspot.com", kind="blogger",
         feed="https://kay-darakbang.blogspot.com/feeds/posts/default?alt=json&max-results=20",
         memo="웅님 직접 운영"),
    dict(id="sajagu_insta", name="사자구 인스타", owner="콩", platform="SNS",
         url="https://www.instagram.com/sajagu_com/", kind="sns",
         memo="@sajagu_com · 로그인 벽이라 외부 확인 제한"),
    dict(id="sajagu_threads", name="사자구 스레드", owner="콩", platform="SNS",
         url="https://www.threads.com/@sajagu_com/", kind="sns",
         memo="@sajagu_com · 스레드"),
]


# --------------------------------------------------------------------------
# 유틸
# --------------------------------------------------------------------------
def clean_text(s: str | None) -> str:
    """HTML 엔티티를 완전히 디코딩한다 (이중 인코딩 &amp;mdash; 까지)."""
    if not s:
        return ""
    s = re.sub(r"\s+", " ", s).strip()
    for _ in range(4):
        d = html.unescape(s)
        d = unquote(d) if "&" not in d and "%" in d else d
        if d == s:
            break
        s = d
    return s.strip()


def to_kst(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=KST)
    return dt.astimezone(KST)


def parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    v = value.strip()
    try:  # Atom / ISO ('2026-11-30T17:00:00.000+09:00', '2026-11-16T12:01:58')
        return to_kst(datetime.fromisoformat(v.replace("Z", "+00:00")))
    except ValueError:
        pass
    try:  # RFC 822 ('Mon, 30 Nov 2026 14:00:30 +0900')
        return to_kst(parsedate_to_datetime(v))
    except (TypeError, ValueError):
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y.%m.%d", "%Y-%m-%d"):
        try:
            return to_kst(datetime.strptime(v[:19], fmt))
        except ValueError:
            continue
    return None


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat(timespec="seconds") if dt else None


class Fetcher:
    """HTTP 조회 (재시도 1회, 지연시간 계측)."""

    def __init__(self, timeout: float = 20.0, retries: int = 1):
        self.timeout = timeout
        self.retries = retries
        self.session = requests.Session()
        self.session.headers.update(HEADERS)

    def get(self, url: str) -> dict:
        last = ""
        for attempt in range(self.retries + 1):
            t0 = time.perf_counter()
            try:
                r = self.session.get(url, timeout=self.timeout, allow_redirects=True)
                ms = int((time.perf_counter() - t0) * 1000)
                return {"ok": r.status_code < 400, "status": r.status_code,
                        "ms": ms, "url": r.url, "content": r.content,
                        "headers": r.headers, "error": None}
            except Exception as exc:  # noqa: BLE001
                last = f"{type(exc).__name__}: {exc}"
                time.sleep(1.2 * (attempt + 1))
        return {"ok": False, "status": None, "ms": None, "url": url,
                "content": b"", "headers": {}, "error": last}


# --------------------------------------------------------------------------
# 수집기 — 채널 종류별
# --------------------------------------------------------------------------
def collect_tistory(ch: dict, f: Fetcher, now: datetime, limit: int) -> dict:
    out = {"post_count": None, "count_basis": None, "posts": [], "notes": []}
    probes = []

    if ch.get("sitemap"):
        r = f.get(ch["sitemap"])
        probes.append(("sitemap", r))
        if r["ok"]:
            txt = r["content"].decode("utf-8", "replace")
            locs = re.findall(r"<loc>\s*(.*?)\s*</loc>", txt)
            posts = [l for l in locs
                     if "/entry/" in l or re.search(r"tistory\.com/\d+/?$", l)]
            out["post_count"] = len(posts)
            out["count_basis"] = "sitemap.xml 공개 글"
            # 글 URL 의 lastmod 만 (블로그 첫 화면 lastmod 는 조회시각이라 제외)
            mods = []
            for block in re.findall(r"<url>(.*?)</url>", txt, re.S):
                loc = re.search(r"<loc>\s*(.*?)\s*</loc>", block)
                mod = re.search(r"<lastmod>\s*(.*?)\s*</lastmod>", block)
                if not (loc and mod):
                    continue
                if "/entry/" in loc.group(1) or re.search(r"tistory\.com/\d+/?$", loc.group(1)):
                    d = parse_date(mod.group(1))
                    if d:
                        mods.append(d)
            if mods:
                out["notes"].append(f"사이트맵 글 lastmod 최신 {max(mods):%Y-%m-%d %H:%M}")

    fr = f.get(ch["feed"])
    probes.append(("rss", fr))
    if fr["ok"]:
        try:
            root = ET.fromstring(fr["content"])
            items = root.findall("./channel/item")[:limit]
            for it in items:
                link = (it.findtext("link") or "").strip()
                out["posts"].append({
                    "title": clean_text(it.findtext("title")),
                    "link": link,
                    "published": iso(parse_date(it.findtext("pubDate"))),
                    "channel_id": ch["id"],
                })
        except ET.ParseError as exc:
            out["notes"].append(f"RSS 파싱 실패: {exc}")

    out["probes"] = probes
    return out


def collect_blogger(ch: dict, f: Fetcher, now: datetime, limit: int) -> dict:
    out = {"post_count": None, "count_basis": None, "posts": [], "notes": []}
    r = f.get(ch["feed"])
    out["probes"] = [("feed", r)]
    if r["ok"]:
        try:
            feed = json.loads(r["content"].decode("utf-8", "replace"))["feed"]
            total = feed.get("openSearch$totalResults", {}).get("$t")
            if total is not None:
                out["post_count"] = int(total)
                out["count_basis"] = "Blogger 피드 totalResults"
            for e in feed.get("entry", [])[:limit]:
                link = ""
                for l in e.get("link", []):
                    if l.get("rel") == "alternate":
                        link = l.get("href", "")
                        break
                out["posts"].append({
                    "title": clean_text(e.get("title", {}).get("$t")),
                    "link": link,
                    "published": iso(parse_date(e.get("published", {}).get("$t"))),
                    "channel_id": ch["id"],
                })
        except (json.JSONDecodeError, KeyError) as exc:
            out["notes"].append(f"피드 파싱 실패: {exc}")
    return out


def collect_wordpress(ch: dict, f: Fetcher, now: datetime, limit: int) -> dict:
    out = {"post_count": None, "count_basis": None, "posts": [], "notes": []}
    r = f.get(ch["feed"])
    out["probes"] = [("wp-json", r)]
    if r["ok"]:
        total = r["headers"].get("X-WP-Total")
        if total is not None:
            out["post_count"] = int(total)
            out["count_basis"] = "WP REST X-WP-Total"
        try:
            for p in json.loads(r["content"].decode("utf-8", "replace"))[:limit]:
                out["posts"].append({
                    "title": clean_text(re.sub(r"<[^>]+>", "", p.get("title", {}).get("rendered", ""))),
                    "link": p.get("link", ""),
                    "published": iso(parse_date(p.get("date"))),
                    "channel_id": ch["id"],
                })
            out["notes"].append("WP 날짜는 사이트 표준시(Asia/Seoul)로 해석")
        except json.JSONDecodeError as exc:
            out["notes"].append(f"REST 파싱 실패: {exc}")
    return out


def collect_naver(ch: dict, f: Fetcher, now: datetime, limit: int) -> dict:
    out = {"post_count": None, "count_basis": None, "posts": [], "notes": []}
    probes = []

    r = f.get(f"https://rss.blog.naver.com/{ch['blog_id']}.xml")
    probes.append(("rss", r))
    if r["ok"]:
        try:
            root = ET.fromstring(r["content"])
            for it in root.findall("./channel/item")[:limit]:
                out["posts"].append({
                    "title": clean_text(it.findtext("title")),
                    "link": clean_text(it.findtext("link")),
                    "published": iso(parse_date(it.findtext("pubDate"))),
                    "channel_id": ch["id"],
                })
        except ET.ParseError as exc:
            out["notes"].append(f"RSS 파싱 실패: {exc}")

    # 전체 글 수 (네이버 내부 목록 API — 공개 블로그에서 응답)
    c = f.get("https://blog.naver.com/PostTitleListAsync.naver"
              f"?blogId={ch['blog_id']}&countPerPage=1&currentPage=1")
    probes.append(("count", c))
    if c["ok"]:
        m = re.search(r'"totalCount"\s*:\s*"?(\d+)', c["content"].decode("utf-8", "replace"))
        if m:
            out["post_count"] = int(m.group(1))
            out["count_basis"] = "네이버 글 목록 totalCount"
    out["probes"] = probes
    return out


def collect_site(ch: dict, f: Fetcher, now: datetime, limit: int) -> dict:
    out = {"post_count": None, "count_basis": None, "posts": [], "notes": []}
    r = f.get(ch["url"])
    out["probes"] = [("page", r)]
    if r["ok"]:
        txt = r["content"].decode("utf-8", "replace")
        title = re.search(r"<title[^>]*>(.*?)</title>", txt, re.S | re.I)
        if title:
            out["notes"].append(f"페이지 제목: {clean_text(title.group(1))[:80]}")
        out["notes"].append(f"응답 {len(r['content']):,} bytes")
    return out


def collect_sns(ch: dict, f: Fetcher, now: datetime, limit: int) -> dict:
    out = {"post_count": None, "count_basis": None, "posts": [], "notes": []}
    r = f.get(ch["url"])
    out["probes"] = [("page", r)]
    if r["ok"]:
        login_wall = "/accounts/login" in (r["url"] or "")
        if login_wall:
            out["notes"].append("로그인 페이지로 리다이렉트 — 외부에서 공개 피드 확인 불가")
            out["login_wall"] = True
        else:
            txt = r["content"].decode("utf-8", "replace")
            og = re.search(r'property="og:description"\s+content="([^"]*)"', txt)
            if og and clean_text(og.group(1)):
                out["notes"].append(clean_text(og.group(1))[:120])
            else:
                out["notes"].append("공개 페이지 응답 확인 (글 수 미집계)")
    return out


COLLECTORS = {
    "tistory": collect_tistory,
    "blogger": collect_blogger,
    "wordpress": collect_wordpress,
    "naver": collect_naver,
    "site": collect_site,
    "sns": collect_sns,
}

PLATFORM_GROUP = {
    "티스토리": "티스토리",
    "블로그스팟": "블로그스팟",
    "워드프레스": "워드프레스",
    "네이버": "웹앱·SNS",
    "웹앱": "웹앱·SNS",
    "SNS": "웹앱·SNS",
}


def build_channel(ch: dict, f: Fetcher, now: datetime, limit: int) -> dict:
    collector = COLLECTORS[ch["kind"]]
    try:
        data = collector(ch, f, now, limit)
    except Exception as exc:  # noqa: BLE001  — 한 채널 실패가 전체를 멈추지 않게
        data = {"post_count": None, "count_basis": None, "posts": [],
                "notes": [f"수집 예외: {type(exc).__name__}: {exc}"], "probes": []}

    probes = data.get("probes", [])
    statuses = [p["status"] for _, p in probes if p.get("status") is not None]
    latencies = [p["ms"] for _, p in probes if p.get("ms") is not None]
    errors = [p["error"] for _, p in probes if p.get("error")]

    if not probes:
        status = ERROR
    elif all(p["ok"] for _, p in probes) and not data.get("login_wall"):
        status = OK
    elif any(p["ok"] for _, p in probes):
        status = WARN
    else:
        status = ERROR

    posts = [p for p in data.get("posts", []) if p.get("title")]
    posts.sort(key=lambda p: p.get("published") or "", reverse=True)
    latest = posts[0]["published"] if posts else None

    return {
        "id": ch["id"],
        "name": ch["name"],
        "owner": ch["owner"],
        "platform": ch["platform"],
        "platform_group": PLATFORM_GROUP.get(ch["platform"], "웹앱·SNS"),
        "url": ch["url"],
        "memo": ch["memo"],
        "status": status,
        "http_status": max(statuses) if statuses else None,
        "latency_ms": max(latencies) if latencies else None,
        "post_count": data.get("post_count"),
        "count_basis": data.get("count_basis"),
        "latest_post_at": latest,
        "posts": posts[:6],
        "notes": data.get("notes", []),
        "errors": errors,
    }


def human_label(dt: datetime) -> str:
    wd = "월화수목금토일"[dt.weekday()]
    return f"{dt:%Y-%m-%d} ({wd}) {dt:%H:%M:%S} KST"


def main() -> int:
    ap = argparse.ArgumentParser(description="크림 통합 관제 대시보드 데이터 수집기")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.json"))
    ap.add_argument("--timeout", type=float, default=20.0)
    ap.add_argument("--per-channel-posts", type=int, default=20)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    started = datetime.now(KST)
    f = Fetcher(timeout=args.timeout)

    t0 = time.perf_counter()
    with futures.ThreadPoolExecutor(max_workers=8) as pool:
        jobs = {pool.submit(build_channel, ch, f, started, args.per_channel_posts): ch
                for ch in CHANNELS}
        results = []
        for job in futures.as_completed(jobs):
            results.append(job.result())
    elapsed = round(time.perf_counter() - t0, 1)

    order = {ch["id"]: i for i, ch in enumerate(CHANNELS)}
    results.sort(key=lambda c: order[c["id"]])

    # ---- 요약 집계 ----
    today = started.date()
    day_ago = started - timedelta(hours=24)

    counts = {"티스토리": 0, "블로그스팟": 0, "워드프레스": 0, "네이버": 0}
    counted_channels = 0
    for c in results:
        if c["post_count"] is None:
            continue
        counted_channels += 1
        if c["platform"] in counts:
            counts[c["platform"]] += c["post_count"]

    timeline, posts_today, posts_24h = [], 0, 0
    for c in results:
        for p in c["posts"]:
            dt = parse_date(p["published"])
            if dt is None:
                continue
            if dt.date() == today:
                posts_today += 1
            if dt >= day_ago:
                posts_24h += 1
            timeline.append({
                "channel_id": c["id"],
                "channel": c["name"],
                "owner": c["owner"],
                "platform": c["platform"],
                "platform_group": c["platform_group"],
                "title": p["title"],
                "link": p["link"],
                "published": p["published"],
            })
    timeline.sort(key=lambda p: p["published"] or "", reverse=True)

    stat = {s: sum(1 for c in results if c["status"] == s) for s in (OK, WARN, ERROR)}
    total_posts = sum(counts.values())

    data = {
        "generated_at": iso(started),
        "generated_at_label": human_label(started),
        "collect_seconds": elapsed,
        "window": {
            "today": today.isoformat(),
            "last24h_from": iso(day_ago),
            "feed_window_note": "각 채널 피드의 최근 글만 집계합니다 (Blogger 최대 20건, Tistory RSS 20건 이내).",
        },
        "summary": {
            "channels": len(results),
            "channels_ok": stat[OK],
            "channels_warn": stat[WARN],
            "channels_error": stat[ERROR],
            "channels_counted": counted_channels,
            "total_posts": total_posts,
            "total_posts_by_platform": counts,
            "total_posts_blog_tistory": counts["티스토리"] + counts["블로그스팟"],
            "posts_today": posts_today,
            "posts_24h": posts_24h,
            "by_owner": {
                o: sum(1 for c in results if c["owner"] == o)
                for o in ("크림", "콩", "웅님")
            },
        },
        "channels": results,
        "timeline": timeline,
        "notes": [
            "티스토리 글 수는 sitemap.xml 의 공개 글 URL 수입니다 (Tistory /category 의 글 수와 일치).",
            "블로그스팟 글 수는 Blogger 피드 openSearch:totalResults 값입니다.",
            "워드프레스·네이버는 각각 WP REST X-WP-Total, 네이버 글 목록 totalCount 입니다.",
            "웹앱·SNS 채널은 HTTP 응답 상태만 확인하며 글 수를 세지 않습니다.",
            "모든 시각은 Asia/Seoul(KST) 기준이며, 제목의 HTML 엔티티는 디코딩해 표시합니다.",
        ],
    }

    with open(args.out, "w", encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=2)

    if not args.quiet:
        print(f"■ 크림 통합 관제 — {human_label(started)}  ({elapsed}s)")
        print(f"{'담당':<4}{'플랫폼':<11}{'채널':<22}{'상태':<6}{'글':>6}  {'최근 발행':<17} HTTP")
        print("-" * 84)
        for c in results:
            latest = parse_date(c["latest_post_at"])
            post_n = "-" if c["post_count"] is None else f"{c['post_count']:,}"
            print(f"{c['owner']:<4}{c['platform']:<11}{c['name'][:20]:<22}"
                  f"{c['status']:<6}{post_n:>6}  "
                  f"{(latest.strftime('%Y-%m-%d %H:%M') if latest else '-'):<17}"
                  f"{c['http_status']}")
            for e in c["errors"]:
                print(f"    ! {e}")
        s = data["summary"]
        print("-" * 84)
        print(f"채널 {s['channels']}곳 (정상 {s['channels_ok']} / 확인 {s['channels_warn']} / 오류 {s['channels_error']})")
        print(f"누적 공개 글 {s['total_posts']:,}편  " +
              " · ".join(f"{k} {v:,}" for k, v in s["total_posts_by_platform"].items() if v))
        print(f"오늘({today}) 발행 {s['posts_today']}편 · 최근 24시간 {s['posts_24h']}편")
        print(f"→ {args.out}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
