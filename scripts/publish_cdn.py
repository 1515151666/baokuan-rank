# -*- coding: utf-8 -*-
"""把 docs/day.json、docs/hour.json 同步到国内对象存储（腾讯云 COS / 阿里云 OSS）。

环境变量（在 GitHub 仓库 Secrets 里配）：
  CDN_PROVIDER      cos | oss            （不填则整个步骤跳过）
  CDN_BASE          对外访问前缀，例如 https://cdn.example.com/baokuan-rank/
  COS_SECRET_ID / COS_SECRET_KEY / COS_BUCKET / COS_REGION
  OSS_ACCESS_KEY_ID / OSS_ACCESS_KEY_SECRET / OSS_BUCKET / OSS_ENDPOINT
"""
import os
import sys

DOCS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")
FILES = ("day.json", "hour.json")
CONTENT_TYPE = "application/json; charset=utf-8"
CACHE_CONTROL = "public, max-age=60"


def push_cos():
    from qcloud_cos import CosConfig, CosS3Client

    cfg = CosConfig(Region=os.environ["COS_REGION"],
                    SecretId=os.environ["COS_SECRET_ID"],
                    SecretKey=os.environ["COS_SECRET_KEY"],
                    Scheme="https")
    client = CosS3Client(cfg)
    bucket = os.environ["COS_BUCKET"]
    prefix = os.environ.get("CDN_PREFIX", "baokuan-rank/")
    for name in FILES:
        path = os.path.join(DOCS, name)
        with open(path, "rb") as f:
            body = f.read()
        client.put_object(Bucket=bucket, Key=prefix + name, Body=body,
                          ContentType=CONTENT_TYPE, CacheControl=CACHE_CONTROL)
        print("COS uploaded", prefix + name, len(body), "bytes")


def push_oss():
    import oss2

    auth = oss2.Auth(os.environ["OSS_ACCESS_KEY_ID"], os.environ["OSS_ACCESS_KEY_SECRET"])
    bucket = oss2.Bucket(auth, os.environ["OSS_ENDPOINT"], os.environ["OSS_BUCKET"])
    prefix = os.environ.get("CDN_PREFIX", "baokuan-rank/")
    for name in FILES:
        path = os.path.join(DOCS, name)
        with open(path, "rb") as f:
            body = f.read()
        bucket.put_object(prefix + name, body, headers={
            "Content-Type": CONTENT_TYPE,
            "Cache-Control": CACHE_CONTROL,
        })
        print("OSS uploaded", prefix + name, len(body), "bytes")


def main():
    provider = (os.environ.get("CDN_PROVIDER") or "").strip().lower()
    if not provider:
        print("CDN_PROVIDER 未配置，跳过对象存储同步（Pages 仍是主源）")
        return 0
    if provider == "cos":
        push_cos()
    elif provider == "oss":
        push_oss()
    else:
        print("未知 CDN_PROVIDER:", provider)
        return 1
    print("CDN_BASE =", os.environ.get("CDN_BASE", "(未配置)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
