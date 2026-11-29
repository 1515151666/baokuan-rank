# -*- coding: utf-8 -*-
"""云端刷新（GitHub Actions）：星图榜单 + TikHub 互动数 -> docs/day.json、docs/hour.json

不依赖本机；状态落在仓库 state/ 目录，随每次提交保留：
  state/hist.json     每个 item 首次进榜的整点（epoch 秒）
  state/stats.json    TikHub 互动数（含 ts / create_time）
  state/usage.json    当日 TikHub 用量与花费（预算控制）
  state/covers.json   封面/时长/剧目名缓存（避免重复查星图）
  state/his.json      临时覆盖表（首次上榜/小时数先按他的来），没有就忽略
"""
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import requests

CST = timezone(timedelta(hours=8))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
STATE = os.path.join(ROOT, "state")

XT_BASE = "https://www.xingtu.cn/gw/api/ggeneric/"
XT_HEADERS = {"User-Agent": "Baodan/3.1 (Android)", "Accept": "application/json"}
PERIODS = {"day": 1, "hour": 3}

TIKHUB_BASE = "https://api.tikhub.io"
TIKHUB_VIDEO = "/api/v1/douyin/web/fetch_one_video"
TIKHUB_REQ_COST = 0.0009
STATS_MAX = int(os.environ.get("STATS_MAX", "30"))
STATS_AGE_H = float(os.environ.get("STATS_AGE_H", "3"))
STATS_BUDGET = float(os.environ.get("STATS_BUDGET", "0.30"))
ENRICH_MAX = int(os.environ.get("ENRICH_MAX", "30"))
MAX_ITEMS = int(os.environ.get("MAX_ITEMS", "50"))


def log(msg):
    print("[%s] %s" % (datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S"), msg), flush=True)


def hour_floor(ts):
    return int(ts // 3600 * 3600)


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def get_json(url, params=None, headers=None, retries=3, timeout=25):
    for i in range(retries):
        try:
            r = requests.get(url, params=params, headers=headers or XT_HEADERS, timeout=timeout)
            if r.status_code == 200:
                return json.loads(r.content.decode("utf-8"))
        except Exception as e:
            last = e
        time.sleep(1 + i)
    return {}


def fetch_rank(period, limit):
    body = get_json(XT_BASE + "get_video_rank_list", {"rank_by": 1, "rank_period": PERIODS[period]})
    items = []
    for r in (body.get("video_rank_info") or [])[:limit]:
        items.append({
            "rank": r.get("rank"),
            "comprehensive_index": float(r.get("comprehensive_index") or 0),
            "item_id": str(r.get("item_id") or ""),
            "task_id": str(r.get("task_id") or ""),
            "task_name": r.get("task_name") or "",
            "task_icon": r.get("task_icon") or "",
            "video_title": r.get("video_title") or "",
            "author_name": r.get("author_name") or "",
            "author_avatar": r.get("author_avatar") or "",
            "play": float(r.get("play") or 0),
            "cost": float(r.get("cost") or 0),
        })
    return items


def enrich_covers(items, covers):
    """补封面/时长/剧目名，每个 item 只查一次，单轮最多 ENRICH_MAX 条。"""
    todo = [it for it in items if it["item_id"] and not (covers.get(it["item_id"]) or {}).get("cover")]
    done = 0
    for it in todo:
        if done >= ENRICH_MAX:
            break
        meta = get_json(XT_BASE + "get_rank_video_info",
                        {"item_id": it["item_id"], "task_id": it["task_id"]}, retries=2)
        rec = {"cover": "", "duration": 0, "playlet_name": meta.get("playlet_name") or ""}
        vid = meta.get("video_id") or ""
        if vid:
            info = get_json(XT_BASE + "get_video_info", {"video_id": vid}, retries=2)
            rec["cover"] = info.get("cover") or ""
            rec["duration"] = info.get("duration") or 0
        if rec["cover"]:
            covers[it["item_id"]] = rec
            done += 1
        time.sleep(0.15)
    for it in items:
        rec = covers.get(it["item_id"]) or {}
        it["cover"] = rec.get("cover") or ""
        it["duration"] = rec.get("duration") or 0
        it["playlet_name"] = rec.get("playlet_name") or ""
    return done


def tikhub_fetch(key, aid):
    headers = {"Authorization": "Bearer " + key, "Accept": "application/json"}
    for i in range(2):
        try:
            r = requests.get(TIKHUB_BASE + TIKHUB_VIDEO, params={"aweme_id": aid}, headers=headers, timeout=30)
            if r.status_code == 200:
                detail = ((r.json().get("data") or {}).get("aweme_detail")) or {}
                st = detail.get("statistics") or {}
                if st:
                    play = ""
                    try:
                        video = detail.get("video") or {}
                        urls = ((video.get("play_addr") or {}).get("url_list") or [])
                        if urls:
                            play = str(urls[0])
                        elif video.get("bit_rate"):
                            rates = sorted(video["bit_rate"], key=lambda x: -(x.get("bit_rate") or 0))
                            urls = ((rates[0].get("play_addr") or {}).get("url_list") or [])
                            if urls:
                                play = str(urls[0])
                    except Exception:
                        play = ""
                    return ({"ok": True,
                             "like": int(st.get("digg_count") or 0),
                             "comment": int(st.get("comment_count") or 0),
                             "collect": int(st.get("collect_count") or 0),
                             "share": int(st.get("share_count") or 0),
                             "create_time": int(detail.get("create_time") or 0),
                             "play_url": play}, "")
                return (None, "no statistics")
            if r.status_code in (401, 402, 403, 429):
                return (None, "HTTP %s %s" % (r.status_code, (r.text or "")[:80]))
        except Exception as e:
            if i == 1:
                return (None, "%s: %s" % (type(e).__name__, e))
        time.sleep(1.5)
    return (None, "unknown")


def refresh_stats(periods, stats, key):
    threshold = hour_floor(time.time()) - 3600  # 本轮只跑整点
    usage = load(os.path.join(STATE, "usage.json"), {})
    today = datetime.now(CST).strftime("%Y-%m-%d")
    if usage.get("date") != today:
        usage = {"date": today, "requests": 0, "cost": 0.0}
    budget_left = max(0.0, STATS_BUDGET - float(usage.get("cost") or 0))
    allowance = min(STATS_MAX, int(budget_left / TIKHUB_REQ_COST))
    if allowance <= 0:
        log("tikhub budget exhausted today ($%.4f/$%.2f)" % (usage["cost"], STATS_BUDGET))
        return usage

    now = time.time()
    todo = []
    for period, items in periods.items():
        for idx, it in enumerate(items):
            aid = it["item_id"]
            if not aid:
                continue
            prev = stats.get(aid) or {}
            age = now - float(prev.get("ts") or 0)
            if prev.get("ok") and STATS_AGE_H > 0 and age < STATS_AGE_H * 3600:
                continue
            prio = 0 if not prev.get("ok") else (1 if idx < 5 else 2)
            todo.append((prio, -age, it))
    todo.sort(key=lambda x: (x[0], x[1]))
    todo = todo[:allowance]
    log("tikhub plan: %d items (budget left $%.4f)" % (len(todo), budget_left))

    used = 0
    ok = 0
    for _, _, it in todo:
        aid = it["item_id"]
        res, err = tikhub_fetch(key, aid)
        used += 1
        if res:
            res.update({"ts": time.time(), "rank": it["rank"], "author": it["author_name"], "source": "tikhub"})
            stats[aid] = res
            ok += 1
        else:
            log("stats FAIL rank=%s %s" % (it["rank"], err[:80]))
            if "HTTP 401" in err or "HTTP 402" in err or "HTTP 429" in err:
                break
        time.sleep(0.2)
    usage["requests"] = int(usage.get("requests") or 0) + used
    usage["cost"] = round(float(usage.get("cost") or 0) + used * TIKHUB_REQ_COST, 4)
    log("tikhub used %d (ok=%d), today $%.4f" % (used, ok, usage["cost"]))
    return usage


def his_overrides():
    data = load(os.path.join(STATE, "his.json"), {})
    if not data.get("enabled"):
        return []
    out = []
    for it in data.get("items") or []:
        author = (it.get("author") or "").strip()
        title = (it.get("title") or "").strip()
        first = it.get("first_rank") or ""
        if not author or len(first) < 19:
            continue
        try:
            ts = int(datetime.fromisoformat(first).replace(tzinfo=CST).timestamp())
        except Exception:
            continue
        hours_at = None
        if it.get("hours_at"):
            try:
                hours_at = int(datetime.fromisoformat(str(it["hours_at"])).replace(tzinfo=CST).timestamp())
            except Exception:
                hours_at = None
        out.append({"board": it.get("board") or "", "author": author, "title": title,
                    "ts": hour_floor(ts),
                    "hours": None if it.get("hours") is None else int(it["hours"]),
                    "hours_at": None if hours_at is None else hour_floor(hours_at)})
    return out


def pick_his(overrides, author, title, period):
    for o in overrides:
        if o["board"] and o["board"] != period:
            continue
        if o["author"] in (author or "") and (not o["title"] or o["title"] in (title or "")):
            return o
    return None


def build_doc(period, items, stats, hist, usage, overrides):
    hour_now = hour_floor(time.time())
    rows = []
    for it in items:
        aid = it["item_id"]
        st = stats.get(aid) or {}
        h = hist.get(aid) or {}
        first_ts = hour_floor(float(h.get("first_seen_ts") or hour_now))
        if not h:
            hist[aid] = {"first_seen_ts": first_ts}
        forced = pick_his(overrides, it.get("author_name"), it.get("video_title"), period)
        if forced:
            first_ts = forced["ts"]
        hours = max(1, int((hour_now - first_ts) // 3600) + 1)
        if forced and forced.get("hours") is not None:
            drift = 0 if forced.get("hours_at") is None else max(0, int((hour_now - forced["hours_at"]) // 3600))
            hours = int(forced["hours"]) + drift
        rows.append({
            "rank": it.get("rank"), "item_id": aid, "task_id": it.get("task_id") or "",
            "task_name": it.get("task_name") or "",
            "video_title": it.get("video_title") or "",
            "author_name": it.get("author_name") or "",
            "author_avatar": it.get("author_avatar") or "",
            "task_icon": it.get("task_icon") or "",
            "cover": it.get("cover") or "",
            "comprehensive_index": it.get("comprehensive_index") or 0,
            "play": it.get("play") or 0, "cost": it.get("cost") or 0,
            "duration": it.get("duration") or 0, "playlet_name": it.get("playlet_name") or "",
            "play_url": st.get("play_url") or "",
            "statistics": {"digg_count": st.get("like", 0), "comment_count": st.get("comment", 0),
                           "collect_count": st.get("collect", 0), "share_count": st.get("share", 0)},
            "first_rank_time": first_ts,
            "rank_hours": hours,
            "create_time": int(st.get("create_time") or 0),
        })
    return {
        "base_resp": {"status_code": 0, "status_message": "success"},
        "fetched_at": datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S"),
        "snapshot_hour": datetime.now(CST).strftime("%Y-%m-%d %H:00"),
        "video_rank_info": rows,
    }


def main():
    key = os.environ.get("TIKHUB_KEY", "").strip()
    stats = load(os.path.join(STATE, "stats.json"), {})
    hist = load(os.path.join(STATE, "hist.json"), {})
    covers = load(os.path.join(STATE, "covers.json"), {})
    overrides = his_overrides()

    periods = {}
    for period in ("day", "hour"):
        items = fetch_rank(period, MAX_ITEMS)
        log("rank %s: %d items" % (period, len(items)))
        periods[period] = items

    if key:
        usage = refresh_stats(periods, stats, key)
    else:
        log("no TIKHUB_KEY, skip stats")
        usage = load(os.path.join(STATE, "usage.json"), {})
        usage.setdefault("date", datetime.now(CST).strftime("%Y-%m-%d"))

    enriched = enrich_covers(periods["day"] + periods["hour"], covers)

    for period in ("day", "hour"):
        doc = build_doc(period, periods[period], stats, hist, usage, overrides)
        save(os.path.join(DOCS, "%s.json" % period), doc)
        log("wrote docs/%s.json rows=%d" % (period, len(doc["video_rank_info"])))

    save(os.path.join(STATE, "stats.json"), stats)
    save(os.path.join(STATE, "hist.json"), hist)
    save(os.path.join(STATE, "covers.json"), covers)
    save(os.path.join(STATE, "usage.json"), usage)
    log("state saved: stats=%d hist=%d covers=%d enrich=%d usage=$%.4f" % (
        len(stats), len(hist), len(covers), enriched, float(usage.get("cost") or 0)))


if __name__ == "__main__":
    main()
