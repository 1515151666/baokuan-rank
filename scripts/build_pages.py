# -*- coding: utf-8 -*-
"""GitHub Actions 版：抓星图榜单 + TikHub 补互动数，输出静态 JSON 给 Pages

产物：
  docs/day.json   日榜（video_rank_info[]，含 statistics）
  docs/hour.json  小时榜
  docs/history.json 首次上榜记录（用于 first_rank_time / rank_hours）
  docs/index.html 简单页面

环境变量：
  TIKHUB_KEY   有就用 TikHub 拉互动数；没有则沿用上次结果
  DATA_DIR     默认 docs
"""
import argparse
import json
import os
import time
from datetime import datetime, timezone, timedelta

import requests

TZ = timezone(timedelta(hours=8))
XT_BASE = "https://www.xingtu.cn/gw/api/ggeneric/"
XT_HEADERS = {"User-Agent": "Baodan/3.1 (Android)", "Accept": "application/json"}
TIKHUB_BASE = "https://api.tikhub.io"
TIKHUB_EP = "/api/v1/douyin/web/fetch_one_video"


def get_json(endpoint, params=None, retries=3):
    for i in range(retries):
        try:
            r = requests.get(XT_BASE + endpoint, params=params, headers=XT_HEADERS, timeout=20)
            j = json.loads(r.content.decode("utf-8"))
            if (j.get("base_resp") or {}).get("status_code") in (0, None):
                return j
        except Exception:
            pass
        time.sleep(1 + i)
    return {}


def fetch_rank(period):
    rp = 1 if period == "day" else 3
    body = get_json("get_video_rank_list", {"rank_by": 1, "rank_period": rp})
    rows = []
    for r in (body.get("video_rank_info") or []):
        rows.append({
            "rank": r.get("rank"),
            "comprehensive_index": r.get("comprehensive_index") or 0,
            "item_id": str(r.get("item_id") or ""),
            "task_id": str(r.get("task_id") or ""),
            "task_name": r.get("task_name") or "",
            "video_title": r.get("video_title") or "",
            "author_name": r.get("author_name") or "",
            "author_avatar": r.get("author_avatar") or "",
            "task_icon": r.get("task_icon") or "",
            "play": r.get("play") or 0,
            "cost": r.get("cost") or 0,
        })
    # 封面/时长
    for it in rows[:60]:
        try:
            meta = get_json("get_rank_video_info", {"item_id": it["item_id"], "task_id": it["task_id"]})
            vid = meta.get("video_id") or ""
            it["playlet_name"] = meta.get("playlet_name") or ""
            if vid:
                info = get_json("get_video_info", {"video_id": vid})
                it["cover"] = info.get("cover") or ""
                it["duration"] = info.get("duration") or 0
        except Exception:
            pass
    return rows


def tikhub_stat(key, aid):
    try:
        r = requests.get(TIKHUB_BASE + TIKHUB_EP, params={"aweme_id": aid},
                         headers={"Authorization": "Bearer " + key}, timeout=25)
        if r.status_code != 200:
            return None
        st = ((r.json().get("data") or {}).get("aweme_detail") or {}).get("statistics") or {}
        if not st:
            return None
        return {"digg_count": int(st.get("digg_count") or 0),
                "comment_count": int(st.get("comment_count") or 0),
                "collect_count": int(st.get("collect_count") or 0),
                "share_count": int(st.get("share_count") or 0)}
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.environ.get("DATA_DIR", "docs"))
    ap.add_argument("--stats-limit", type=int, default=int(os.environ.get("STATS_LIMIT", "30")))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    key = os.environ.get("TIKHUB_KEY", "").strip()
    stats_path = os.path.join(args.out, "stats.json")
    hist_path = os.path.join(args.out, "history.json")
    stats = json.load(open(stats_path, encoding="utf-8")) if os.path.exists(stats_path) else {}
    hist = json.load(open(hist_path, encoding="utf-8")) if os.path.exists(hist_path) else {}

    now = datetime.now(TZ)
    for period, fname in (("day", "day.json"), ("hour", "hour.json")):
        rows = fetch_rank(period)
        # 只给前 N 条更新互动数（省 TikHub 费用），其余沿用缓存
        for i, it in enumerate(rows):
            aid = it["item_id"]
            if not aid:
                continue
            if key and i < args.stats_limit:
                st = tikhub_stat(key, aid)
                if st:
                    stats[aid] = st
            it["statistics"] = stats.get(aid) or {"digg_count": 0, "comment_count": 0,
                                                   "collect_count": 0, "share_count": 0}
            h = hist.setdefault(aid, {})
            if not h.get("first_seen"):
                h["first_seen"] = now.strftime("%Y-%m-%d %H:%M:%S")
            it["first_rank_time"] = h["first_seen"]
            try:
                it["rank_hours"] = round((now - datetime.strptime(h["first_seen"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=TZ)).total_seconds() / 3600, 1)
            except Exception:
                it["rank_hours"] = 0
        out = {"base_resp": {"status_code": 0, "status_message": "success"},
               "fetched_at": now.strftime("%Y-%m-%d %H:%M:%S"),
               "video_rank_info": rows}
        json.dump(out, open(os.path.join(args.out, fname), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("%s: %d rows" % (fname, len(rows)))

    json.dump(stats, open(stats_path, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(hist, open(hist_path, "w", encoding="utf-8"), ensure_ascii=False)

    # 简单页面
    day = json.load(open(os.path.join(args.out, "day.json"), encoding="utf-8"))
    html = ["<!doctype html><meta charset=utf-8><title>爆款素材榜</title>",
            "<style>body{font:14px/1.6 system-ui;background:#f7f7f8;margin:0;padding:16px}",
            ".c{background:#fff;border-radius:10px;padding:10px 12px;margin:8px 0;box-shadow:0 1px 2px #0001}",
            ".r{color:#e33;font-weight:700;margin-right:6px}.m{color:#888;font-size:12px}",
            ".s{color:#555;font-size:12px;margin-top:4px}</style>",
            "<h2>爆款素材 · 日榜</h2><div class=m>更新于 %s</div>" % day.get("fetched_at", "")]
    for it in day["video_rank_info"][:50]:
        st = it.get("statistics") or {}
        html.append('<div class=c><span class=r>No.%s</span><b>%s</b>'
                    '<div class=m>%s · 指数 %.2f · 播放 %s</div>'
                    '<div class=s>赞 %s · 评 %s · 藏 %s · 转 %s</div></div>' % (
                        it.get("rank"), (it.get("video_title") or "")[:40], it.get("author_name") or "",
                        float(it.get("comprehensive_index") or 0), it.get("play") or 0,
                        st.get("digg_count"), st.get("comment_count"), st.get("collect_count"), st.get("share_count")))
    open(os.path.join(args.out, "index.html"), "w", encoding="utf-8").write("\n".join(html))
    print("index.html written")


if __name__ == "__main__":
    main()
