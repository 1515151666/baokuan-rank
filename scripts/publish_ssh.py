# -*- coding: utf-8 -*-
"""把 docs/day.json、docs/hour.json 推到自己的服务器（SFTP）。

环境变量（GitHub Secrets）：
  SSH_HOST     服务器 IP/域名
  SSH_PORT     端口，默认 22
  SSH_USER     用户名
  SSH_KEY      私钥内容（整段，含 BEGIN/END）
  SSH_PATH     目标目录，例如 /var/www/baokuan-rank
  CDN_BASE     对外访问前缀，例如 https://baokuan-rank.example.com/
"""
import os
import sys

DOCS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")
FILES = ("day.json", "hour.json")


def main():
    host = (os.environ.get("SSH_HOST") or "").strip()
    if not host:
        print("SSH_HOST 未配置，跳过服务器同步")
        return 0
    import paramiko

    port = int(os.environ.get("SSH_PORT") or 22)
    user = os.environ.get("SSH_USER") or "root"
    key_text = (os.environ.get("SSH_KEY") or "").replace("\\n", "\n")
    target = os.environ.get("SSH_PATH") or "/var/www/baokuan-rank"

    key = paramiko.RSAKey.from_private_key(__import__("io").StringIO(key_text)) \
        if "BEGIN RSA PRIVATE KEY" in key_text else \
        paramiko.Ed25519Key.from_private_key(__import__("io").StringIO(key_text))

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(hostname=host, port=port, username=user, pkey=key, timeout=20)
    sftp = client.open_sftp()
    try:
        try:
            sftp.stat(target)
        except IOError:
            sftp.mkdir(target)
        for name in FILES:
            local = os.path.join(DOCS, name)
            remote = target.rstrip("/") + "/" + name
            sftp.put(local, remote)
            print("uploaded", remote, os.path.getsize(local), "bytes")
    finally:
        sftp.close()
        client.close()
    print("CDN_BASE =", os.environ.get("CDN_BASE", "(未配置)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
