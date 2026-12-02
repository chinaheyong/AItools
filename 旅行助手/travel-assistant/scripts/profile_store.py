#!/usr/bin/env python3
"""Local Markdown profile storage with optimistic concurrency, backups, and loopback intake server."""
import argparse
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timezone

BUDGET_TIERS = [
    "0~100 元/晚",
    "100~200 元/晚",
    "200~300 元/晚",
    "300~600 元/晚",
    "600~1000 元/晚",
    "1000以上 元/晚",
]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def root_path():
    custom = os.environ.get("TRAVEL_ASSISTANT_HOME")
    return Path(custom).expanduser().resolve() if custom else Path.home() / ".travel-assistant"


def status(root):
    """Check for a profile without opening it or returning personal content."""
    path = root / "profile.md"
    return {"exists": path.exists(), "path": str(path)}


def read(root, confirmed_owner):
    if not confirmed_owner:
        raise ValueError("尚未确认使用此档案；请先选择复用本人档案或为新用户登记。确认复用后才可使用 read --confirmed-owner；仅检查是否存在请用 status。")
    return snapshot(root)


def snapshot(root):
    path = root / "profile.md"
    if not path.exists():
        return {"exists": False, "path": str(path), "sha256": None, "content": None}
    data = path.read_bytes()
    return {"exists": True, "path": str(path), "sha256": digest(data),
            "content": data.decode("utf-8")}


def save(root, source, expected, confirmed):
    if not confirmed:
        raise ValueError("资料尚未确认；仅在用户确认后使用 --confirmed。")
    text = Path(source).read_text(encoding="utf-8")
    if not text.strip() or not text.lstrip().startswith("# "):
        raise ValueError("输入必须是有一级标题的非空 UTF-8 Markdown 资料卡。")
    data = text.encode("utf-8")
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = root / ".profile.lock"
    try:
        fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise ValueError("档案正在被另一操作使用。稍后重读后再试；不要强行覆盖锁。")
    tmp = None
    try:
        os.close(fd)
        current = snapshot(root)
        expected_value = None if expected == "none" else expected
        if current["sha256"] != expected_value:
            raise ValueError("档案已被更新，拒绝覆盖。确认仍为当前用户的档案后，用 read --confirmed-owner 重读并合并本次字段。")
        if current["sha256"] == digest(data):
            return {"saved": False, "unchanged": True, "path": current["path"], "sha256": current["sha256"]}
        backup = None
        if current["exists"]:
            backup_dir = root / "backups"
            backup_dir.mkdir(exist_ok=True, mode=0o700)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            backup = backup_dir / (stamp + "-" + current["sha256"][:12] + ".md")
            with open(backup, "xb") as stream:
                if os.name != "nt":
                    os.chmod(backup, 0o600)
                stream.write((root / "profile.md").read_bytes())
        fd, tmp = tempfile.mkstemp(prefix=".profile-", suffix=".tmp", dir=str(root))
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, root / "profile.md")
        tmp = None
        if os.name != "nt":
            os.chmod(root / "profile.md", 0o600)
        return {"saved": True, "path": str(root / "profile.md"), "sha256": digest(data),
                "backup": str(backup) if backup else None}
    finally:
        if tmp and Path(tmp).exists():
            Path(tmp).unlink()
        lock.unlink(missing_ok=True)


def _clean_val(val):
    v = (val or "").strip()
    if v in {"未提供", "不适用", "不适用或未提供", "未确认"}:
        return ""
    return v


def _extract_field(lines, prefixes):
    for line in lines:
        s = line.strip()
        if s.startswith("- "):
            s = s[2:].strip()
        for prefix in prefixes:
            if s.startswith(prefix):
                return _clean_val(s[len(prefix):])
    return ""


def _split_budget(raw):
    if not raw:
        return "", ""
    for tier in BUDGET_TIERS:
        if raw == tier:
            return tier, ""
        prefix = f"{tier}（补充："
        if raw.startswith(prefix) and raw.endswith("）"):
            return tier, raw[len(prefix):-1].strip()
    return "", raw


def parse_profile_markdown(md_text):
    """Best-effort parse of profile.md back into intake form fields for owner editing."""
    if not md_text:
        return None
    lines = md_text.splitlines()
    members = []
    in_table = False
    for line in lines:
        s = line.strip()
        if s.startswith("|") and "成员称呼" in s:
            in_table = True
            continue
        if in_table:
            if not s.startswith("|"):
                in_table = False
                continue
            cols = [c.strip() for c in s.strip("|").split("|")]
            if not cols or all(set(c) <= {"-", ":"} for c in cols):
                continue
            if len(cols) >= 4:
                name = _clean_val(cols[0])
                role = _clean_val(cols[1])
                age = _clean_val(cols[2])
                height_raw = _clean_val(cols[3])
                height = re.sub(r"\s*cm$", "", height_raw, flags=re.I).strip() if height_raw else ""
                if any([name, role, age, height]):
                    members.append({"name": name, "role": role, "age": age, "height": height})

    budget_raw = _extract_field(lines, [
        "预算（6 档区间优先、手动补充及硬上限）：",
        "预算（币种、每房每晚、是否含税早）：",
        "每房每晚预算：",
        "预算范围：",
    ])
    budget_tier, budget_manual = _split_budget(budget_raw)

    bed_raw = _extract_field(lines, [
        "每张床最低宽度及适用同住组合：",
        "每张床最低宽度：",
        "床宽要求：",
    ])

    return {
        "origin": _extract_field(lines, ["常用出发城市/机场/车站：", "常用出发地："]),
        "members": members,
        "budgetTier": budget_tier,
        "budget": budget_manual,
        "facilities": _extract_field(lines, [
            "位置：安静要求、吃饭/商圈便利度、可接受步行距离：",
            "位置与设施要求：",
            "位置设施与补充：",
        ]),
        "hotel": _extract_field(lines, ["档次/品牌参照：", "酒店档次/品牌：", "酒店偏好："]),
        "rooms": _extract_field(lines, ["常用分房/同床关系：", "分房与同床："]),
        "bed": bed_raw,
        "pace": _extract_field(lines, ["节奏与起床/午休习惯：", "旅行节奏："]),
        "interests": _extract_field(lines, ["兴趣优先级：", "兴趣："]),
        "energy": _extract_field(lines, ["可接受连续步行、楼梯/爬坡、连续乘车时间：", "体力与休息："]),
        "food": _extract_field(lines, ["饮食偏好、忌口/过敏与每餐预算：", "饮食与排队："]),
        "intercity": _extract_field(lines, ["城际交通偏好：", "城际："]),
        "local": _extract_field(lines, ["当地交通偏好：", "当地："]),
        "transportNotes": _extract_field(lines, ["驾驶意愿、行李/推车、座椅需求：", "补充："]),
    }


class _LoopbackServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _run_serve_worker():
    cfg_line = sys.stdin.readline()
    if not cfg_line:
        return 1
    cfg = json.loads(cfg_line)
    token = cfg["token"]
    confirmed_owner = bool(cfg.get("confirmed_owner", False))
    idle_timeout = int(cfg.get("idle_timeout", 1800))

    root = root_path()
    assets_html = Path(__file__).resolve().parent.parent / "assets" / "intake.html"
    if not assets_html.exists():
        sys.stderr.write(json.dumps({"error": f"未找到登记页模板：{assets_html}"}, ensure_ascii=False) + "\n")
        return 1

    if confirmed_owner:
        cur = read(root, True)
        expected_sha = cur["sha256"]
        mode = "edit" if cur["exists"] else "new"
        existing_parsed = parse_profile_markdown(cur["content"]) if cur["exists"] else None
    else:
        st = status(root)
        if st["exists"]:
            sys.stderr.write(json.dumps({"error": "当前目录已有旅行档案，未确认归属前拒绝启动。"}, ensure_ascii=False) + "\n")
            return 1
        expected_sha = None
        mode = "new"
        existing_parsed = None

    state = {
        "expected_sha": expected_sha,
        "mode": mode,
        "existing": existing_parsed,
        "last_active": time.monotonic(),
    }
    save_lock = threading.Lock()
    server_holder = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def _touch(self):
            state["last_active"] = time.monotonic()

        def _send_json(self, code, payload):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _check_token(self, parsed):
            q = urllib.parse.parse_qs(parsed.query)
            got = self.headers.get("X-Intake-Token") or (q.get("token", [""])[0])
            return bool(got) and hmac.compare_digest(got, token)

        def do_GET(self):
            self._touch()
            parsed = urllib.parse.urlparse(self.path)
            if not self._check_token(parsed):
                self._send_json(403, {"error": "无效或缺失访问令牌"})
                return
            if parsed.path == "/":
                body = assets_html.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif parsed.path == "/api/health":
                self._send_json(200, {"ok": True})
            elif parsed.path == "/api/session":
                self._send_json(200, {
                    "connected": True,
                    "mode": state["mode"],
                    "path": str(root / "profile.md"),
                    "existing": state["existing"],
                })
            else:
                self._send_json(404, {"error": "Not found"})

        def do_POST(self):
            self._touch()
            parsed = urllib.parse.urlparse(self.path)
            if not self._check_token(parsed):
                self._send_json(403, {"error": "无效或缺失访问令牌"})
                return
            port = server_holder["server"].server_address[1]
            origin = self.headers.get("Origin")
            if origin and origin != f"http://127.0.0.1:{port}":
                self._send_json(403, {"error": "来源域不被允许"})
                return

            if parsed.path == "/api/close":
                self._send_json(200, {"closing": True})
                threading.Thread(target=server_holder["server"].shutdown, daemon=True).start()
                return

            if parsed.path != "/api/save":
                self._send_json(404, {"error": "Not found"})
                return

            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(400, {"error": "无效的内容长度"})
                return
            if length <= 0 or length > 65536:
                self._send_json(400, {"error": "请求体大小超限或为空"})
                return

            try:
                req = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "无效的 JSON 请求体"})
                return

            markdown = req.get("markdown", "")
            if not isinstance(markdown, str) or not markdown.strip():
                self._send_json(400, {"error": "档案内容不能为空"})
                return

            with save_lock:
                tmp_path = None
                try:
                    fd, tmp_raw = tempfile.mkstemp(prefix=".intake-input-", suffix=".md", dir=tempfile.gettempdir())
                    tmp_path = Path(tmp_raw)
                    with os.fdopen(fd, "w", encoding="utf-8") as fh:
                        fh.write(markdown)
                    if os.name != "nt":
                        os.chmod(tmp_path, 0o600)
                    expected = "none" if state["expected_sha"] is None else state["expected_sha"]
                    res = save(root, str(tmp_path), expected, confirmed=True)
                    state["expected_sha"] = res["sha256"]
                    state["mode"] = "edit"
                    state["existing"] = parse_profile_markdown(markdown)
                    self._send_json(200, {
                        "saved": True,
                        "unchanged": res.get("unchanged", False),
                        "path": res["path"],
                        "sha256": res["sha256"],
                        "backup": res.get("backup"),
                    })
                except (OSError, ValueError) as exc:
                    self._send_json(409, {"error": str(exc)})
                finally:
                    if tmp_path and tmp_path.exists():
                        tmp_path.unlink(missing_ok=True)

    server = _LoopbackServer(("127.0.0.1", 0), Handler)
    server_holder["server"] = server
    port = server.server_address[1]

    def watchdog():
        while True:
            time.sleep(15)
            if time.monotonic() - state["last_active"] > idle_timeout:
                server.shutdown()
                return

    threading.Thread(target=watchdog, daemon=True).start()

    sys.stdout.write(json.dumps({"port": port}) + "\n")
    sys.stdout.flush()

    # Detach stdio cleanly after handshake so parent process can exit immediately
    devnull_fd = os.open(os.devnull, os.O_RDWR)
    os.dup2(devnull_fd, sys.stdout.fileno())
    os.dup2(devnull_fd, sys.stderr.fileno())
    os.close(devnull_fd)

    try:
        server.serve_forever()
    finally:
        server.server_close()
    return 0


def start_intake(root, confirmed_owner, open_browser, idle_timeout):
    if not confirmed_owner:
        st = status(root)
        if st["exists"]:
            raise ValueError(
                "当前目录已有旅行档案；未确认归属前不得读取或覆盖。"
                "本人修改请加 --confirmed-owner；新用户或教学演示请设置全新的 TRAVEL_ASSISTANT_HOME 目录。"
            )
        mode = "new"
    else:
        cur = read(root, True)
        mode = "edit" if cur["exists"] else "new"

    token = secrets.token_urlsafe(24)
    env = dict(os.environ, TRAVEL_ASSISTANT_HOME=str(root))
    proc = subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "_serve-worker"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        start_new_session=True,
        text=True,
    )
    proc.stdin.write(json.dumps({
        "token": token,
        "confirmed_owner": confirmed_owner,
        "idle_timeout": idle_timeout,
    }) + "\n")
    proc.stdin.flush()
    proc.stdin.close()

    line = proc.stdout.readline()
    proc.stdout.close()
    if not line:
        err = proc.stderr.read()
        proc.stderr.close()
        raise ValueError(f"启动本地保存服务失败：{err.strip() or '未知错误'}")
    proc.stderr.close()

    port = json.loads(line)["port"]
    health_url = f"http://127.0.0.1:{port}/api/health?token={urllib.parse.quote(token)}"
    with urllib.request.urlopen(health_url, timeout=5) as resp:
        health = json.loads(resp.read().decode("utf-8"))
        if not health.get("ok"):
            raise ValueError("本地保存服务健康检查未通过。")

    page_url = f"http://127.0.0.1:{port}/?token={urllib.parse.quote(token)}"
    if open_browser:
        if sys.platform == "darwin":
            subprocess.run(["open", page_url], check=False)
        elif os.name == "nt":
            os.startfile(page_url)
        else:
            webbrowser.open(page_url)

    return {
        "started": True,
        "url": page_url,
        "path": str(root / "profile.md"),
        "mode": mode,
        "pid": proc.pid,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="Check existence without reading profile content")
    reader = sub.add_parser("read")
    reader.add_argument("--confirmed-owner", action="store_true",
                        help="Use only after the user has confirmed use of this profile")
    writer = sub.add_parser("save")
    writer.add_argument("--input", required=True)
    writer.add_argument("--expected-sha", required=True, help="SHA from read, or none for a new profile")
    writer.add_argument("--confirmed", action="store_true")

    intake_cmd = sub.add_parser("start-intake", help="Launch loopback HTTP server for one-click profile saving")
    intake_cmd.add_argument("--confirmed-owner", action="store_true",
                            help="Allow prefilling/updating an owner-confirmed existing profile")
    intake_cmd.add_argument("--open", action="store_true", help="Open intake page in system browser")
    intake_cmd.add_argument("--idle-timeout", type=int, default=1800)

    sub.add_parser("_serve-worker", help=argparse.SUPPRESS)

    args = parser.parse_args()
    if args.command == "_serve-worker":
        return _run_serve_worker()

    try:
        root = root_path()
        if args.command == "status":
            result = status(root)
        elif args.command == "read":
            result = read(root, args.confirmed_owner)
        elif args.command == "save":
            result = save(root, args.input, args.expected_sha, args.confirmed)
        else:
            result = start_intake(root, args.confirmed_owner, args.open, args.idle_timeout)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, UnicodeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
