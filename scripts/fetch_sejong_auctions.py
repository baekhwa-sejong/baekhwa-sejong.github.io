#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""백화부동산 홈페이지 「세종시 법원경매」 섹션 데이터 점검·반영 스크립트.

데이터  : baekhwa-web/data/auctions.json
  - 대법원 법원경매정보(courtauction.go.kr) 공개 자료에서 2027-01-02 확인한 세종특별자치시 물건
  - 아파트 / 상가·오피스텔 / 토지 각 8건 (매각기일 2027-01-02 이후 예정, 임박순)

다음과 같이 쓴다.

  # 1) 데이터 파일 점검 (형식·날짜·최저가율·금지어)
  python3 scripts/fetch_sejong_auctions.py --check

  # 2) 데이터 파일을 홈페이지 두 곳에 반영
  #    - baekhwa-web/index.html      (공개 웹)
  #    - baekhwa-homepage/index.html (미니앱 원본) + baekhwa_homepage_standalone.html 재생성
  #    - baekhwa-web/llms.txt 안내 한 줄 · sitemap.xml lastmod
  python3 scripts/fetch_sejong_auctions.py --apply

  # 3) 반영될 <section id="auction"> HTML만 화면에 출력
  python3 scripts/fetch_sejong_auctions.py --print

■ 매일 밤 21:30 자동 업데이트 때 갱신 순서 (상세는 scheduled-actions notes.md)
  1. https://www.courtauction.go.kr/pgj/index.on → [물건상세검색] → 소재지(지번주소) "세종특별자치시" 검색
     (2027-01-02 기준 총 124건, 쪽당 40건 설정 후 1~7쪽 전수 확인)
  2. 유형별(아파트 / 상가·오피스텔 / 토지) 매각기일이 오늘 이후인 물건을 임박순으로 6~8건 고른다.
  3. 각 물건의 목록 화면 표시값(사건번호·물건번호·소재지·내역·용도·감정평가액·최저매각가격(%)·유찰횟수·
     담당계·매각기일·비고)을 data/auctions.json 항목에 그대로 옮겨 적는다. 추정·가공 금지.
  4. meta.as_of 를 오늘 날짜(YYYY-MM-DD)로, meta.fetched_at 을 지금 시각으로 고친다.
  5. python3 scripts/fetch_sejong_auctions.py --check && --apply
  6. baekhwa-web 에서 git commit & push → GitHub Pages 반영 확인.
"""
import argparse
import datetime
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.dirname(HERE)                      # .../baekhwa-web
ROOT = os.path.dirname(SITE)                      # .../workspace
DATA = os.path.join(SITE, "data", "auctions.json")
WEB = os.path.join(SITE, "index.html")
LLMS = os.path.join(SITE, "llms.txt")
SITEMAP = os.path.join(SITE, "sitemap.xml")
HOME = os.path.join(ROOT, "baekhwa-homepage", "index.html")
SA = os.path.join(ROOT, "baekhwa-homepage", "baekhwa_homepage_standalone.html")

BANNED = ["도장", "AI", "마음안", "설이제", "postype", "dojang30", "사기", "전자책", "포스타입", "필명"]

CSS_START = "/* auc-section:style:start */"
CSS_END = "/* auc-section:style:end */"
JS_START = "  /* auc-section:tabs:start */"
JS_END = "  /* auc-section:tabs:end */"

CSS_BLOCK = """
/* auc-section:style:start */
/* ── 세종시 법원경매정보 (경매 물건) ── */
.tablist-3{grid-template-columns:repeat(3,1fr);}
.tablist-3 [role="tab"]{font-size:13.5px;padding:0 2px;letter-spacing:-.02em;}
.tabpanel.auc-panel{padding:0;border:0;border-radius:0;background:transparent;box-shadow:none;}
.auc-meta{margin:0 0 10px;font-size:13.5px;font-weight:600;line-height:1.55;color:var(--gold-ink);}
.auc-list{list-style:none;margin:0;padding:0;display:grid;gap:12px;}
.auc-card{background:var(--paper);border:1px solid var(--line);border-radius:16px;padding:16px 16px 14px;box-shadow:var(--shadow);min-width:0;}
.auc-head{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px 10px;}
.auc-date{margin:0;font-size:13px;font-weight:700;line-height:1.5;color:var(--ink-strong);}
.auc-date span{font-size:11.5px;font-weight:700;letter-spacing:.05em;color:var(--ink-soft);margin-right:6px;}
.auc-date b{font-family:var(--font-num);font-size:17px;font-weight:500;letter-spacing:.02em;color:var(--gold-ink);}
.auc-date em{font-style:normal;font-size:12.5px;font-weight:700;color:var(--ink-soft);margin-left:3px;}
.auc-badge{display:inline-block;padding:2px 10px;border-radius:999px;border:1px solid var(--gold-line);background:rgba(212,168,67,.10);font-size:12px;font-weight:700;line-height:1.5;color:var(--gold-ink);white-space:nowrap;}
.auc-badge.new{background:var(--tab-on-bg);border-color:transparent;color:var(--tab-on-fg);}
.auc-case{margin:8px 0 0;font-size:12.5px;line-height:1.5;color:var(--ink-soft);word-break:keep-all;overflow-wrap:anywhere;}
.auc-panel .auc-name{margin:4px 0 0;font-family:var(--font-display);font-size:17.5px;font-weight:700;line-height:1.45;letter-spacing:-.01em;color:var(--ink-strong);}
.auc-addr{margin:2px 0 0;font-size:13.5px;line-height:1.55;color:var(--ink-soft);}
.auc-facts{margin:12px 0 0;padding:10px 0 0;border-top:1px dashed var(--line-strong);display:grid;grid-template-columns:1fr 1fr;gap:9px 12px;}
.auc-facts > div{min-width:0;}
.auc-facts dt{margin:0;font-size:11.5px;font-weight:700;letter-spacing:.04em;color:var(--gold-ink);}
.auc-facts dd{margin:2px 0 0;font-size:14px;line-height:1.5;color:var(--ink);}
.auc-facts dd b{font-weight:700;color:var(--ink-strong);}
.auc-usage{display:block;margin-top:1px;font-size:11.5px;font-weight:600;line-height:1.45;color:var(--ink-soft);}
.auc-exact{display:block;margin-top:1px;font-family:var(--font-num);font-size:12px;letter-spacing:.01em;color:var(--ink-soft);}
.auc-rate{display:inline-block;margin-left:5px;padding:1px 6px;border-radius:6px;background:rgba(212,168,67,.12);font-size:11.5px;font-weight:700;line-height:1.5;color:var(--gold-ink);white-space:nowrap;}
.auc-memo{margin:11px 0 0;font-size:12.5px;line-height:1.62;color:var(--ink-soft);}
.auc-tags{list-style:none;margin:10px 0 0;padding:0;display:flex;flex-wrap:wrap;gap:6px;}
.auc-tags li{padding:2px 8px;border-radius:6px;border:1px solid var(--line-strong);background:rgba(212,168,67,.06);font-size:12px;font-weight:600;line-height:1.5;color:var(--ink-soft);}
.auc-tags li.warn{border-color:var(--seal);color:var(--seal);background:transparent;}
.auc-src{margin:16px 0 0;font-size:13px;line-height:1.68;color:var(--ink-soft);}
.auc-src + .auc-src{margin-top:4px;}
.auc-cta{margin-top:16px;display:grid;gap:12px;padding:18px 16px;background:var(--paper);border:1px solid var(--gold-line);border-radius:16px;box-shadow:var(--shadow);}
.auc-cta p{margin:0;font-size:14px;line-height:1.68;color:var(--ink-soft);}
.auc-cta p strong{display:block;margin-bottom:5px;font-family:var(--font-display);font-size:19px;font-weight:700;line-height:1.4;color:var(--ink-strong);}
.auc-btns{display:grid;gap:8px;}
.auc-btn{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:1px;min-height:52px;padding:7px 14px;border-radius:12px;border:1.5px solid transparent;text-align:center;text-decoration:none;transition:transform .12s ease;}
.auc-btn span{font-size:14px;font-weight:700;line-height:1.35;}
.auc-btn b{font-family:var(--font-num);font-size:17px;font-weight:600;letter-spacing:.02em;line-height:1.25;}
.auc-btn:active{transform:scale(.988);}
.auc-btn.gold{background:var(--gold);color:#0E1F3A;}
.auc-btn.line{border-color:var(--line-strong);background:transparent;color:var(--ink);}
.auc-form-note{margin:10px 0 0;font-size:12.5px;line-height:1.62;color:var(--ink-soft);}
@media (min-width:600px){
  .auc-btns{grid-template-columns:1.35fr 1fr;}
}
@media (min-width:840px){
  .auc-list{grid-template-columns:1fr 1fr;gap:14px;}
  .auc-cta{grid-template-columns:minmax(0,1fr) minmax(0,1.15fr);align-items:center;gap:18px;padding:20px 22px;}
}
/* auc-section:style:end */
"""

JS_BLOCK = JS_START + """
  /* ── 2. 탭 (상담 분야 · 세종 경매 물건 유형) ───────────────── */
  function initTablist(tablist, storageKey) {
    var tabs = Array.prototype.slice.call(tablist.querySelectorAll('[role="tab"]'));
    if (!tabs.length) { return; }

    function selectTab(tab, moveFocus) {
      tabs.forEach(function (t) {
        var on = (t === tab);
        t.setAttribute('aria-selected', on ? 'true' : 'false');
        t.tabIndex = on ? 0 : -1;
        var panel = document.getElementById(t.getAttribute('aria-controls'));
        if (panel) { panel.hidden = !on; }
      });
      try { window.sessionStorage.setItem(storageKey, tab.id); } catch (e) {}
      if (moveFocus) { tab.focus(); }
    }

    tabs.forEach(function (tab) {
      tab.addEventListener('click', function () { selectTab(tab, false); });
      tab.addEventListener('keydown', function (ev) {
        var i = tabs.indexOf(tab);
        var next = null;
        if (ev.key === 'ArrowRight' || ev.key === 'ArrowDown') { next = tabs[(i + 1) % tabs.length]; }
        else if (ev.key === 'ArrowLeft' || ev.key === 'ArrowUp') { next = tabs[(i - 1 + tabs.length) % tabs.length]; }
        else if (ev.key === 'Home') { next = tabs[0]; }
        else if (ev.key === 'End') { next = tabs[tabs.length - 1]; }
        if (next) { ev.preventDefault(); selectTab(next, true); }
      });
    });

    var startTab = null;
    try {
      var savedTab = window.sessionStorage.getItem(storageKey);
      if (savedTab) { startTab = document.getElementById(savedTab); }
    } catch (e) {}
    if (startTab && tabs.indexOf(startTab) !== -1) { selectTab(startTab, false); }
    else { selectTab(tabs[0], false); }
  }

  Array.prototype.slice.call(document.querySelectorAll('[role="tablist"]')).forEach(function (list) {
    initTablist(list, list.getAttribute('data-storage-key') || 'bh_tab');
  });
""" + JS_END

# 예전(탭이 한 그룹이던) 스크립트 블록 — 있으면 위 JS_BLOCK으로 바꾼다.
OLD_JS_RE = re.compile(
    r"  /\* ── 2\. 상담 분야 탭 ─+ \*/\n.*?  if \(startTab && tabs\.indexOf\(startTab\) !== -1\) \{ selectTab\(startTab, false\); \}\n  else if \(tabs\.length\) \{ selectTab\(tabs\[0\], false\); \}\n",
    re.S)

FOOT_LINK = '<a href="#auction">세종 경매정보</a>'


# ── 값 formatting ────────────────────────────────────────────
def esc(s):
    return html.escape(str(s), quote=True)


def comma(n):
    return "{:,}".format(int(n))


def krw(n):
    """예: 603000000 → '6억 300만원', 2234000 → '223만 4,000원'."""
    n = int(n)
    eok, rest = divmod(n, 100000000)
    man, won = divmod(rest, 10000)
    parts = []
    if eok:
        parts.append("%d억" % eok)
    if man:
        parts.append("%s만" % comma(man))
    if won:
        parts.append("%s원" % comma(won))
    if parts and not parts[-1].endswith("원"):
        parts[-1] += "원"
    return " ".join(parts)


def load():
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)


def check(data):
    errs = []
    meta = data.get("meta", {})
    as_of = meta.get("as_of", "")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", as_of):
        errs.append("meta.as_of 형식 오류: %r" % as_of)
    cats = data.get("categories", [])
    if [c.get("id") for c in cats] != ["apt", "shop", "land"]:
        errs.append("categories는 apt/shop/land 3개여야 함")
    seen = set()
    for c in cats:
        items = c.get("items", [])
        if not (6 <= len(items) <= 8):
            errs.append("%s: 건수 %d (6~8건이어야 함)" % (c.get("id"), len(items)))
        dates = [i.get("sale_date", "") for i in items]
        if dates != sorted(dates):
            errs.append("%s: 매각기일 임박순이 아님 %s" % (c.get("id"), dates))
        for i in items:
            key = (i.get("case_no"), i.get("item_no"))
            if key in seen:
                errs.append("중복 물건 %s" % (key,))
            seen.add(key)
            sd = i.get("sale_date", "")
            try:
                d = datetime.date.fromisoformat(sd)
                if as_of and d <= datetime.date.fromisoformat(as_of):
                    errs.append("%s: 매각기일 %s 가 기준일 %s 이후가 아님" % (i.get("case_no"), sd, as_of))
            except ValueError:
                errs.append("%s: 매각기일 형식 오류 %r" % (i.get("case_no"), sd))
            for k in ("court", "dept", "case_no", "item_no", "name", "address", "usage", "kind", "area"):
                if not i.get(k):
                    errs.append("%s: %s 값 없음" % (i.get("case_no"), k))
            v, p, r = i.get("valuation"), i.get("min_price"), i.get("min_rate")
            if not isinstance(v, int) or not isinstance(p, int) or not isinstance(r, int):
                errs.append("%s: 금액/비율 형식 오류" % i.get("case_no"))
            elif v <= 0 or p <= 0 or p > v:
                errs.append("%s: 감정가·최저가 범위 오류" % i.get("case_no"))
            else:
                calc = round(p / v * 100)
                if abs(calc - r) > 1:
                    errs.append("%s: 최저가율 %d%% ≠ 계산 %d%%" % (i.get("case_no"), r, calc))
            if not isinstance(i.get("unsold_count"), int) or i["unsold_count"] < 0:
                errs.append("%s: 유찰횟수 오류" % i.get("case_no"))
    text = json.dumps(data, ensure_ascii=False)
    for w in BANNED:
        if re.search(re.escape(w), text, re.I):
            errs.append("금지어 포함: %s" % w)
    return errs


# ── HTML 렌더 ────────────────────────────────────────────────
def render_card(i):
    if i.get("unsold_count", 0) == 0:
        badge = '<span class="auc-badge new">신건</span>'
    else:
        badge = '<span class="auc-badge">유찰 %d회</span>' % i["unsold_count"]
    usage = ""
    if i.get("usage") and i["usage"] not in i.get("kind", ""):
        usage = '<span class="auc-usage">법원 용도: %s</span>' % esc(i["usage"])
    rate = '<span class="auc-rate">감정가의 %d%%</span>' % i["min_rate"]
    memo = ""
    if i.get("memo"):
        memo = '\n          <p class="auc-memo">법원 공고: %s</p>' % esc(i["memo"])
    tags = ""
    if i.get("tags"):
        lis = []
        for t in i["tags"]:
            cls = ' class="warn"' if ("대항력" in t or "분묘" in t) else ""
            lis.append("<li%s>%s</li>" % (cls, esc(t)))
        tags = '\n          <ul class="auc-tags" aria-label="특이사항">%s</ul>' % "".join(lis)
    y, m, d = i["sale_date"].split("-")
    return f"""        <li class="auc-card">
          <div class="auc-head">
            <p class="auc-date"><span>매각기일</span><b>{y}.{m}.{d}</b><em>({esc(i['weekday'])})</em></p>
            {badge}
          </div>
          <p class="auc-case">{esc(i['court'])} {esc(i['dept'])} · {esc(i['case_no'])} · 물건번호 {esc(i['item_no'])}</p>
          <h3 class="auc-name">{esc(i['name'])}</h3>
          <p class="auc-addr">{esc(i['address'])}</p>
          <dl class="auc-facts">
            <div><dt>유형</dt><dd>{esc(i['kind'])}{usage}</dd></div>
            <div><dt>면적</dt><dd>{esc(i['area'])}</dd></div>
            <div><dt>감정가</dt><dd>{krw(i['valuation'])}<span class="auc-exact">{comma(i['valuation'])}원</span></dd></div>
            <div><dt>최저매각가</dt><dd><b>{krw(i['min_price'])}</b>{rate}<span class="auc-exact">{comma(i['min_price'])}원</span></dd></div>
          </dl>{memo}{tags}
        </li>"""


def render_section(data):
    meta = data["meta"]
    as_of = meta["as_of"]
    cats = data["categories"]
    out = []
    out.append('  <section class="sheet" id="auction" aria-labelledby="h-auction">')
    out.append('    <div class="wrap">')
    out.append('      <header class="section-head">')
    out.append('        <p class="kicker">법원경매정보</p>')
    out.append('        <h2 id="h-auction">세종시 법원경매<br>진행 물건</h2>')
    out.append('        <p class="sec-lead">대법원 법원경매정보(courtauction.go.kr)에 공고된 세종특별자치시 매각 예정 물건을 매각기일이 가까운 순으로 아파트, 상가·오피스텔, 토지로 나눠 정리했습니다. 어느 법원에서 진행하는지와 물건번호까지 함께 적었으니 상담 전에 확인해 보세요.</p>')
    out.append('      </header>')
    out.append('')
    out.append('      <div class="tabs auc-tabs">')
    out.append('        <div class="tablist tablist-3" role="tablist" aria-label="세종 경매 물건 유형" data-storage-key="bh_auc_tab">')
    for k, c in enumerate(cats):
        sel = "true" if k == 0 else "false"
        ti = "0" if k == 0 else "-1"
        out.append('          <button type="button" role="tab" id="auc-tab-%s" aria-controls="auc-panel-%s" aria-selected="%s" tabindex="%s">%s</button>' % (c["id"], c["id"], sel, ti, esc(c["label"])))
    out.append('        </div>')
    out.append('        <div class="tabpanels">')
    for k, c in enumerate(cats):
        items = c["items"]
        hid = "" if k == 0 else " hidden"
        out.append('          <div class="tabpanel auc-panel" role="tabpanel" id="auc-panel-%s" aria-labelledby="auc-tab-%s" tabindex="0"%s>' % (c["id"], c["id"], hid))
        out.append('            <p class="auc-meta">%s %d건 · 매각기일 %s %s %s · 임박순</p>' % (
            esc(c["label"]), len(items), items[0]["sale_date"], "~", items[-1]["sale_date"]))
        out.append('            <ul class="auc-list">')
        for i in items:
            out.append(render_card(i))
        out.append('            </ul>')
        out.append('          </div>')
    out.append('        </div>')
    out.append('      </div>')
    out.append('')
    out.append('      <p class="auc-src">출처: 대법원 법원경매정보(courtauction.go.kr) 공개 자료 · 기준일 %s</p>' % as_of)
    out.append('      <p class="auc-src">※ 법원 기일 변경·취하·정정 가능성이 있으므로 입찰 전 반드시 매각물건명세서·현황조사서·감정평가서·등기부등본을 직접 확인하세요.</p>')
    out.append('')
    out.append('      <div class="auc-cta">')
    out.append('        <p><strong>매수신청대리 · 권리분석 상담</strong>경매는 권리분석과 현장 확인이 먼저입니다. 사건번호와 물건번호를 알려 주시면 매각물건명세서·임차인 현황·매수인이 인수하게 되는 권리를 함께 짚어 드립니다. 입찰을 준비하신다면 매수신청대리 가능 여부와 보증금 준비 일정도 같이 확인해 드립니다.</p>')
    out.append('        <div class="auc-btns">')
    out.append('          <a class="auc-btn gold" href="tel:0448664552"><span>매수신청대리 · 권리분석 상담</span><b>044-866-4552</b></a>')
    out.append('          <a class="auc-btn line" href="tel:01051193999"><span>휴대폰 전화 상담</span><b>010-5119-3999</b></a>')
    out.append('        </div>')
    out.append('      </div>')
    out.append('      <p class="auc-form-note">* 매물 접수 폼은 매매·전세·월세 매물 접수용이라, 경매 상담은 전화로 연결됩니다.</p>')
    out.append('    </div>')
    out.append('  </section>')
    return "\n".join(out) + "\n"


# ── 파일 반영 ────────────────────────────────────────────────
def apply_to_html(path, section_html, is_web):
    s = open(path, encoding="utf-8").read()
    orig = s

    # 1) 섹션: 있으면 교체, 없으면 FAQ 앞에 삽입
    m = re.search(r'  <section class="sheet" id="auction"[\s\S]*?\n  </section>\n', s)
    if m:
        s = s[:m.start()] + section_html + s[m.end():]
        action = "replaced"
    else:
        anchor = '  <section class="sheet" id="faq"'
        if s.count(anchor) != 1:
            raise SystemExit("FAQ section anchor not found in " + path)
        s = s.replace(anchor, section_html + "\n" + anchor, 1)
        action = "inserted"

    # 2) CSS
    if CSS_START in s:
        a = s.index(CSS_START)
        b = s.index(CSS_END) + len(CSS_END)
        s = s[:a] + CSS_BLOCK.strip("\n") + s[b:]
    else:
        if s.count("</style>") != 1:
            raise SystemExit("</style> anchor error in " + path)
        s = s.replace("</style>", CSS_BLOCK.strip("\n") + "\n</style>", 1)

    # 3) JS 탭
    if JS_START in s:
        a = s.index(JS_START)
        b = s.index(JS_END) + len(JS_END)
        s = s[:a] + JS_BLOCK.strip("\n") + s[b:]
    else:
        m = OLD_JS_RE.search(s)
        if not m:
            raise SystemExit("legacy tab script not found in " + path)
        s = s[:m.start()] + JS_BLOCK.strip("\n") + "\n" + s[m.end():]

    # 4) 푸터 퀵링크 (한 번만)
    if FOOT_LINK not in s:
        anchor = '    <div class="foot-links">\n'
        if s.count(anchor) != 1:
            raise SystemExit("foot-links anchor error in " + path)
        s = s.replace(anchor, anchor + "      " + FOOT_LINK + "\n", 1)

    # 5) 웹 전용: 검색 키워드에 경매 추가 (한 번만)
    if is_web:
        kw = '세종 전월세, 계약 전 체크리스트"'
        if kw in s and "세종 법원경매" not in s:
            s = s.replace(kw, '세종 전월세, 세종 법원경매, 세종 아파트 경매, 계약 전 체크리스트"', 1)

    if s != orig:
        open(path, "w", encoding="utf-8").write(s)
    return action


def update_llms(data):
    s = open(LLMS, encoding="utf-8").read()
    line = ("- 세종시 법원경매 정보 — 대법원 법원경매정보(courtauction.go.kr) 공개 자료 기준(기준일 %s)으로 "
            "아파트·상가/오피스텔·토지 진행 물건을 매각기일 임박순으로 홈페이지 ‘세종시 법원경매’ 섹션에 안내합니다.\n" % data["meta"]["as_of"])
    if "세종시 법원경매 정보" in s:
        s = re.sub(r"- 세종시 법원경매 정보[^\n]*\n", line, s, count=1)
    else:
        anchor = "- 상담 지역: 세종특별자치시 전 지역 (세종 밖 지역은 가능 여부를 먼저 확인한 뒤 안내)\n"
        if anchor not in s:
            raise SystemExit("llms.txt anchor not found")
        s = s.replace(anchor, anchor + line, 1)
    open(LLMS, "w", encoding="utf-8").write(s)


def update_sitemap(data):
    s = open(SITEMAP, encoding="utf-8").read()
    s2 = re.sub(r"<lastmod>\d{4}-\d{2}-\d{2}</lastmod>", "<lastmod>%s</lastmod>" % data["meta"]["as_of"], s)
    if s2 != s:
        open(SITEMAP, "w", encoding="utf-8").write(s2)


def rebuild_standalone():
    import base64

    home = open(HOME, encoding="utf-8").read()

    def inline(match):
        fn = match.group(1)
        p = os.path.join(os.path.dirname(HOME), fn)
        b = open(p, "rb").read()
        mime = "image/png" if fn.endswith(".png") else "image/jpeg"
        return 'src="data:%s;base64,%s"' % (mime, base64.b64encode(b).decode("ascii"))

    standalone = re.sub(r'src="([A-Za-z0-9_\-]+\.(?:jpg|png))"', inline, home)
    assert 'src="logo.jpg"' not in standalone
    open(SA, "w", encoding="utf-8").write(standalone)
    return len(standalone)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--print", dest="show", action="store_true")
    args = ap.parse_args()
    data = load()

    if args.check or not (args.apply or args.show):
        errs = check(data)
        print("데이터:", DATA)
        print("기준일:", data["meta"]["as_of"], "· 조회:", data["meta"]["query"])
        for c in data["categories"]:
            items = c["items"]
            print(" [%s] %d건 · %s ~ %s" % (c["id"], len(items), items[0]["sale_date"], items[-1]["sale_date"]))
            for i in items:
                print("   %s (%s) %s | %s | 감정 %s원 → 최저 %s원 (%d%%) | %s | %s" % (
                    i["sale_date"], i["weekday"], i["case_no"], i["name"],
                    comma(i["valuation"]), comma(i["min_price"]), i["min_rate"],
                    "신건" if i["unsold_count"] == 0 else "유찰 %d회" % i["unsold_count"],
                    " / ".join(i["tags"]) or "-"))
        if errs:
            print("\n검증 실패:")
            for e in errs:
                print("  -", e)
            sys.exit(1)
        print("\n검증 통과 (24건, 날짜·비율·금지어 이상 없음)")
        if not (args.apply or args.show):
            return

    if args.show:
        sys.stdout.write(render_section(data))
        return

    if args.apply:
        errs = check(data)
        if errs:
            print("검증 실패로 반영을 멈춥니다:")
            for e in errs:
                print("  -", e)
            sys.exit(1)
        sec = render_section(data)
        a = apply_to_html(WEB, sec, True)
        b = apply_to_html(HOME, sec, False)
        update_llms(data)
        update_sitemap(data)
        n = rebuild_standalone()
        print("baekhwa-web/index.html      section", a)
        print("baekhwa-homepage/index.html section", b)
        print("llms.txt · sitemap.xml 갱신")
        print("baekhwa_homepage_standalone.html 재생성:", n, "bytes")


if __name__ == "__main__":
    main()
