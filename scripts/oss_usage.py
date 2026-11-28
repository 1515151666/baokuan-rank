# -*- coding: utf-8 -*-
"""统计 OSS 访问日志：每天请求数、独立 IP 数、流量、按小时分布、热门路径。

数据来源：Bucket 的访问日志（已开启，写到 access-logs/ 前缀，延迟约 1-3 小时）。
输出：docs/usage.json（只有汇总数字，不含任何 IP 明细）
"""
import gzip
import io
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

import oss2

CST = timezone(timedelta(hours=8))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "usage.json")

BUCKET = os.environ.get("OSS_BUCKET") or "baodan88888-rank"
ENDPOINT = os.environ.get("OSS_ENDPOINT") or "https://oss-cn-hangzhou.aliyuncs.com"
AK = os.environ.get("OSS_ACCESS_KEY_ID", "")
SK = os.environ.get("OSS_ACCESS_KEY_SECRET", "")
PREFIX = os.environ.get("LOG_PREFIX") or "access-logs/"
DAYS = int(os.environ.get("USAGE_DAYS") or 14)

RE_TIME = re.compile(r"(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}|\[\d{2}/\w{3}/\d{4}:\d{2}:\d{2}:\d{2})")
RE_IP = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
RE_OP = re.compile(r"^[A-Z][A-Za-z]{2,}$")


def parse(line):
    """返回 (date, hour, ip, path, status, bytes) 或 None。"""
    toks = line.split()
    if len(toks) < 10:
        return None
    tm = None
    ti = -1
    for i, t in enumerate(toks[:5]):
        m = RE_TIME.search(t)
        if m:
            tm, ti = m.group(1), i
            break
    if not tm:
        return None
    try:
        if tm.startswith("["):
            dt = datetime.strptime(tm[1:], "%d/%b/%Y:%H:%M:%S")
        else:
            dt = datetime.fromisoformat(tm.replace(" ", "T")[:19])
    except Exception:
        return None
    ip = toks[ti + 1] if ti + 1 < len(toks) and RE_IP.match(toks[ti + 1]) else ""
    path = ""
    status = 0
    sent = 0
    for t in toks[ti + 1:]:
        if not path and t.endswith(".json"):
            path = t.rsplit("/", 1)[-1]
        if not status and re.match(r"^[1-5]\d{2}$", t):
            status = int(t)
        elif status and not sent and re.match(r"^\d+$", t):
            sent = int(t)
            break
    return (dt.strftime("%Y-%m-%d"), dt.hour, ip, path, status, sent)


def main():
    if not AK or not SK:
        print("缺少 OSS 访问密钥，跳过")
        return 0
    bucket = oss2.Bucket(oss2.Auth(AK, SK), ENDPOINT, BUCKET)
    cutoff = datetime.now(CST) - timedelta(days=DAYS)
    per_day = defaultdict(lambda: {"requests": 0, "ips": set(), "bytes": 0, "hourly": [0] * 24})
    paths = Counter()
    files = 0
    scanned = 0
    for obj in oss2.ObjectIterator(bucket, prefix=PREFIX):
        if not obj.key.endswith(".gz"):
            continue
        try:
            raw = bucket.get_object(obj.key).read()
            text = gzip.decompress(raw).decode("utf-8", "replace")
        except Exception:
            continue
        files += 1
        for line in text.splitlines():
            row = parse(line)
            if not row:
                continue
            day, hour, ip, path, status, sent = row
            if day < cutoff.strftime("%Y-%m-%d"):
                continue
            d = per_day[day]
            d["requests"] += 1
            d["bytes"] += sent
            d["hourly"][hour] += 1
            if ip:
                d["ips"].add(ip)
            if path:
                paths[path] += 1
        scanned += len(text.splitlines())

    days = []
    for day in sorted(per_day):
        d = per_day[day]
        days.append({
            "date": day,
            "requests": d["requests"],
            "unique_ips": len(d["ips"]),
            "bytes": d["bytes"],
            "hourly": d["hourly"],
        })
    out = {
        "updated_at": datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S"),
        "bucket": BUCKET,
        "log_files": files,
        "lines": scanned,
        "days": days,
        "top_paths": dict(paths.most_common(10)),
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    # 顺手把汇总也发到 OSS，方便国内直接看
    try:
        bucket.put_object("baokuan-rank/usage.json",
                          json.dumps(out, ensure_ascii=False, indent=1).encode(),
                          headers={"Content-Type": "application/json; charset=utf-8",
                                   "Cache-Control": "public, max-age=300"})
        print("usage.json 已上传 OSS: baokuan-rank/usage.json")
    except Exception as e:
        print("usage.json 上传 OSS 失败:", str(e)[:120])
    print("log files:", files, "lines:", scanned, "days:", len(days))
    for d in days[-7:]:
        print(" %s requests=%d unique_ips=%d MB=%.2f" % (
            d["date"], d["requests"], d["unique_ips"], d["bytes"] / 1048576.0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
