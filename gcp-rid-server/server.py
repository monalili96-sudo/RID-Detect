#!/usr/bin/env python3
"""
RID Detect GCP 中继与态势平台服务端（零外部依赖 · Python3 + SQLite WAL）
完全兼容：
  1) 4G 侦测器固件 (firmware-4g/src/modem_m800.cpp)
  2) RID Detect Android App (findrid-android/.../CloudClient.kt)

默认同时监听 80 与 8080 端口（通过 FINDRID_PORTS 环境变量配置），支持：
  GET  /api/health
  POST /api/auth/login
  POST /api/auth/register
  POST /api/devices/<sn>/heartbeat
  GET/POST /api/devices
  PUT/DELETE /api/devices/<sn>
  POST /api/rid/upload
  GET  /api/map/snapshot
  GET  /api/records
  GET  /api/track
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import signal
import sqlite3
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

VERSION = "1.0.0-gcp"
API_PREFIX = "/api"
DB_PATH = os.environ.get("FINDRID_DB", "/opt/findrid/data/rid.db")
PORTS_ENV = os.environ.get("FINDRID_PORTS", "80,8080")
ADMIN_USER = os.environ.get("FINDRID_ADMIN_USER", "findrid")
ADMIN_PASS = os.environ.get("FINDRID_ADMIN_PASS", "")
ONLINE_SECONDS = int(os.environ.get("FINDRID_ONLINE_SECONDS", "180"))
DEDUP_SECONDS = int(os.environ.get("FINDRID_DEDUP_SECONDS", "5"))
ALLOW_REGISTER = os.environ.get("FINDRID_ALLOW_REGISTER", "true").lower() == "true"

DB_LOCK = threading.Lock()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def epoch_to_iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def hash_password(password: str, iterations: int = 120000) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, it_s, salt_hex, dk_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(it_s),
        )
        return hmac.compare_digest(dk.hex(), dk_hex)
    except Exception:
        return False


class Store:
    def __init__(self, db_path: str):
        parent = os.path.dirname(os.path.abspath(db_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with DB_LOCK:
            self.conn.execute("PRAGMA journal_mode=WAL;")
            self.conn.execute("PRAGMA synchronous=NORMAL;")
            self._init_schema()
            self._ensure_admin()

    def _init_schema(self):
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                display_name TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                status TEXT NOT NULL DEFAULT 'active',
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tokens (
                token TEXT PRIMARY KEY,
                account_id INTEGER NOT NULL,
                client_type TEXT NOT NULL DEFAULT 'web',
                expires_at REAL NOT NULL,
                revoked INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS detectors (
                sn TEXT PRIMARY KEY,
                account_id INTEGER NOT NULL,
                name TEXT,
                model TEXT,
                fw_version TEXT,
                lat REAL,
                lon REAL,
                lat_wgs84 REAL,
                lon_wgs84 REAL,
                battery INTEGER,
                last_seen REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS targets_latest (
                detector_sn TEXT NOT NULL,
                ua_id TEXT NOT NULL,
                account_id INTEGER NOT NULL,
                ua_type INTEGER NOT NULL DEFAULT 2,
                lat REAL,
                lon REAL,
                lat_wgs84 REAL,
                lon_wgs84 REAL,
                alt REAL DEFAULT 0,
                speed REAL DEFAULT 0,
                rssi INTEGER DEFAULT -80,
                last_seen REAL NOT NULL,
                PRIMARY KEY (detector_sn, ua_id)
            );
            CREATE TABLE IF NOT EXISTS records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_id TEXT,
                detector_sn TEXT NOT NULL,
                account_id INTEGER NOT NULL,
                ua_id TEXT NOT NULL,
                ua_type INTEGER NOT NULL DEFAULT 2,
                model TEXT,
                lat REAL,
                lon REAL,
                lat_wgs84 REAL,
                lon_wgs84 REAL,
                alt REAL DEFAULT 0,
                speed REAL DEFAULT 0,
                rssi INTEGER DEFAULT -80,
                device_ts REAL,
                server_ts REAL NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_records_sn_ua_ts
                ON records(detector_sn, ua_id, server_ts DESC);
            CREATE INDEX IF NOT EXISTS idx_records_acct_ts
                ON records(account_id, server_ts DESC);
            """
        )
        self.conn.commit()

    def _ensure_admin(self):
        row = self.conn.execute(
            "SELECT id FROM accounts WHERE username = ?", (ADMIN_USER,)
        ).fetchone()
        if row is None and ADMIN_PASS:
            self.conn.execute(
                "INSERT INTO accounts (username, password_hash, display_name, role, status, created_at) "
                "VALUES (?, ?, ?, 'admin', 'active', ?)",
                (ADMIN_USER, hash_password(ADMIN_PASS), "FindRID 管理员", time.time()),
            )
            self.conn.commit()

    def authenticate(self, username: str, password: str, client_type: str = "web"):
        with DB_LOCK:
            row = self.conn.execute(
                "SELECT id, username, password_hash, display_name, role, status "
                "FROM accounts WHERE username = ?",
                (username,),
            ).fetchone()
            if not row or not verify_password(password, row["password_hash"]):
                return None, "invalid_credentials"
            if row["status"] != "active":
                return None, "disabled"
            token = secrets.token_hex(32)
            now = time.time()
            days = 30 if client_type == "mp" else 7
            exp = now + days * 86400
            self.conn.execute(
                "INSERT INTO tokens (token, account_id, client_type, expires_at, revoked, created_at) "
                "VALUES (?, ?, ?, ?, 0, ?)",
                (token, row["id"], client_type or "web", exp, now),
            )
            self.conn.commit()
            return {
                "token": token,
                "role": row["role"],
                "display_name": row["display_name"],
                "expires_at": epoch_to_iso(exp),
                "must_change_pwd": False,
                "caps": {
                    "upload": True,
                    "device_edit": row["role"] in ("admin", "superadmin"),
                    "alarm_config": True,
                    "export": True,
                },
            }, None

    def register(self, username: str, password: str, display_name: str = ""):
        if not ALLOW_REGISTER:
            return None, "register_disabled"
        uname = (username or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{3,32}", uname):
            return None, "invalid_username"
        if not password or len(password) < 6:
            return None, "weak_password"
        with DB_LOCK:
            dup = self.conn.execute("SELECT id FROM accounts WHERE username = ?", (uname,)).fetchone()
            if dup:
                return None, "username_exists"
            dname = display_name.strip() if display_name and display_name.strip() else uname
            self.conn.execute(
                "INSERT INTO accounts (username, password_hash, display_name, role, status, created_at) "
                "VALUES (?, ?, ?, 'operator', 'active', ?)",
                (uname, hash_password(password), dname, time.time()),
            )
            self.conn.commit()
            return {"ok": True, "username": uname}, None

    def actor_by_token(self, token: str):
        if not token:
            return None
        now = time.time()
        with DB_LOCK:
            row = self.conn.execute(
                "SELECT a.id AS account_id, a.username, a.display_name, a.role, a.status, t.expires_at "
                "FROM tokens t JOIN accounts a ON t.account_id = a.id "
                "WHERE t.token = ? AND t.revoked = 0",
                (token,),
            ).fetchone()
            if not row or row["status"] != "active" or row["expires_at"] < now:
                return None
            return dict(row)

    def upsert_heartbeat(self, sn: str, actor: dict, body: dict):
        sn_clean = sn.strip().upper()
        now = time.time()
        lat = body.get("lat")
        lon = body.get("lon")
        lat_w = body.get("lat_wgs84")
        lon_w = body.get("lon_wgs84")
        bat = body.get("battery")
        name = body.get("name")
        model = body.get("model")
        fw = body.get("fw_version")
        with DB_LOCK:
            existing = self.conn.execute(
                "SELECT name, model, fw_version, lat, lon, lat_wgs84, lon_wgs84, battery "
                "FROM detectors WHERE sn = ?",
                (sn_clean,),
            ).fetchone()
            if existing is None:
                self.conn.execute(
                    "INSERT INTO detectors (sn, account_id, name, model, fw_version, lat, lon, lat_wgs84, lon_wgs84, battery, last_seen) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (sn_clean, actor["account_id"], name, model or "H589", fw, lat, lon, lat_w, lon_w, bat, now),
                )
            else:
                self.conn.execute(
                    "UPDATE detectors SET "
                    "account_id = ?, "
                    "name = COALESCE(?, name), "
                    "model = COALESCE(?, model), "
                    "fw_version = COALESCE(?, fw_version), "
                    "lat = COALESCE(?, lat), "
                    "lon = COALESCE(?, lon), "
                    "lat_wgs84 = COALESCE(?, lat_wgs84), "
                    "lon_wgs84 = COALESCE(?, lon_wgs84), "
                    "battery = COALESCE(?, battery), "
                    "last_seen = ? "
                    "WHERE sn = ?",
                    (actor["account_id"], name, model, fw, lat, lon, lat_w, lon_w, bat, now, sn_clean),
                )
            self.conn.commit()
        return {"ok": True, "server_ts": utc_now_iso()}

    def upload_rid_batch(self, actor: dict, body: dict):
        sn = str(body.get("detector_sn") or "").strip().upper()
        if not sn:
            sn = "UNKNOWN"
        model = body.get("model") or body.get("fw_version") or "H589"
        fw = body.get("fw_version")
        batch_id = str(body.get("batch_id") or "")
        records = body.get("records")
        if not isinstance(records, list) or not records:
            return None, "missing_records"

        now = time.time()
        accepted = 0
        with DB_LOCK:
            self.conn.execute(
                "INSERT INTO detectors (sn, account_id, model, fw_version, last_seen) "
                "VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(sn) DO UPDATE SET "
                "account_id = excluded.account_id, "
                "model = COALESCE(excluded.model, detectors.model), "
                "fw_version = COALESCE(excluded.fw_version, detectors.fw_version), "
                "last_seen = excluded.last_seen",
                (sn, actor["account_id"], model, fw, now),
            )
            for rec in records:
                if not isinstance(rec, dict):
                    continue
                ua_id = str(rec.get("ua_id") or "").strip()
                if not ua_id:
                    continue
                ua_type = int(rec.get("ua_type") if rec.get("ua_type") is not None else 2)
                lat = rec.get("lat")
                lon = rec.get("lon")
                lat_w = rec.get("lat_wgs84")
                lon_w = rec.get("lon_wgs84")
                alt = float(rec.get("alt") or 0.0)
                spd = float(rec.get("speed") or 0.0)
                rssi = int(rec.get("rssi") if rec.get("rssi") is not None else -80)
                dev_ts = rec.get("device_ts")

                self.conn.execute(
                    "INSERT INTO targets_latest (detector_sn, ua_id, account_id, ua_type, lat, lon, lat_wgs84, lon_wgs84, alt, speed, rssi, last_seen) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(detector_sn, ua_id) DO UPDATE SET "
                    "account_id = excluded.account_id, ua_type = excluded.ua_type, "
                    "lat = excluded.lat, lon = excluded.lon, lat_wgs84 = excluded.lat_wgs84, lon_wgs84 = excluded.lon_wgs84, "
                    "alt = excluded.alt, speed = excluded.speed, rssi = excluded.rssi, last_seen = excluded.last_seen",
                    (sn, ua_id, actor["account_id"], ua_type, lat, lon, lat_w, lon_w, alt, spd, rssi, now),
                )

                # 去重窗口内更新最新记录，超过去重窗口追加一条新轨迹/架次记录
                prev = self.conn.execute(
                    "SELECT id, server_ts FROM records WHERE detector_sn = ? AND ua_id = ? "
                    "ORDER BY id DESC LIMIT 1",
                    (sn, ua_id),
                ).fetchone()
                if prev and (now - prev["server_ts"]) < DEDUP_SECONDS:
                    self.conn.execute(
                        "UPDATE records SET lat=?, lon=?, lat_wgs84=?, lon_wgs84=?, alt=?, speed=?, rssi=?, updated_at=? WHERE id=?",
                        (lat, lon, lat_w, lon_w, alt, spd, rssi, now, prev["id"]),
                    )
                else:
                    self.conn.execute(
                        "INSERT INTO records (batch_id, detector_sn, account_id, ua_id, ua_type, model, lat, lon, lat_wgs84, lon_wgs84, alt, speed, rssi, device_ts, server_ts, updated_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (batch_id, sn, actor["account_id"], ua_id, ua_type, model, lat, lon, lat_w, lon_w, alt, spd, rssi, dev_ts, now, now),
                    )
                accepted += 1
            self.conn.commit()
        return {"ok": True, "accepted": accepted, "server_ts": utc_now_iso()}, None

    def map_snapshot(self, actor: dict, aging_minutes: int = 30):
        now = time.time()
        cutoff = now - max(1, aging_minutes) * 60
        is_admin = actor["role"] in ("admin", "superadmin")
        with DB_LOCK:
            if is_admin:
                dets = self.conn.execute("SELECT * FROM detectors ORDER BY last_seen DESC").fetchall()
                tgts = self.conn.execute(
                    "SELECT * FROM targets_latest WHERE last_seen >= ? ORDER BY last_seen DESC",
                    (cutoff,),
                ).fetchall()
            else:
                dets = self.conn.execute(
                    "SELECT * FROM detectors WHERE account_id = ? ORDER BY last_seen DESC",
                    (actor["account_id"],),
                ).fetchall()
                tgts = self.conn.execute(
                    "SELECT * FROM targets_latest WHERE account_id = ? AND last_seen >= ? ORDER BY last_seen DESC",
                    (actor["account_id"], cutoff),
                ).fetchall()
        det_list = [
            {
                "sn": d["sn"],
                "name": d["name"] or "",
                "model": d["model"] or "H589",
                "lat": d["lat"],
                "lon": d["lon"],
                "battery": d["battery"],
                "online": (now - d["last_seen"]) <= ONLINE_SECONDS,
                "last_seen_at": epoch_to_iso(d["last_seen"]),
            }
            for d in dets
        ]
        tgt_list = [
            {
                "ua_id": t["ua_id"],
                "ua_type": t["ua_type"],
                "detector_sn": t["detector_sn"],
                "lat": t["lat"],
                "lon": t["lon"],
                "alt": t["alt"],
                "speed": t["speed"],
                "rssi": t["rssi"],
                "last_seen_at": epoch_to_iso(t["last_seen"]),
            }
            for t in tgts
        ]
        return {"server_time": utc_now_iso(), "detectors": det_list, "targets": tgt_list}

    def list_records(self, actor: dict, page: int = 1, page_size: int = 20, sn: str = None, ua_id: str = None):
        is_admin = actor["role"] in ("admin", "superadmin")
        clauses = []
        params = []
        if not is_admin:
            clauses.append("account_id = ?")
            params.append(actor["account_id"])
        if sn:
            clauses.append("detector_sn = ?")
            params.append(sn.strip().upper())
        if ua_id:
            clauses.append("ua_id = ?")
            params.append(ua_id.strip())
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        limit = max(1, min(200, page_size))
        offset = max(0, (max(1, page) - 1) * limit)
        with DB_LOCK:
            total = self.conn.execute(f"SELECT COUNT(*) FROM records {where}", params).fetchone()[0]
            rows = self.conn.execute(
                f"SELECT * FROM records {where} ORDER BY server_ts DESC, id DESC LIMIT ? OFFSET ?",
                params + [limit, offset],
            ).fetchall()
        return {
            "total": total,
            "page": page,
            "page_size": limit,
            "records": [
                {
                    "id": r["id"],
                    "detector_sn": r["detector_sn"],
                    "ua_id": r["ua_id"],
                    "ua_type": r["ua_type"],
                    "model": r["model"],
                    "lat": r["lat"],
                    "lon": r["lon"],
                    "lat_wgs84": r["lat_wgs84"],
                    "lon_wgs84": r["lon_wgs84"],
                    "alt": r["alt"],
                    "speed": r["speed"],
                    "rssi": r["rssi"],
                    "device_ts": r["device_ts"],
                    "server_ts": epoch_to_iso(r["server_ts"]),
                    "updated_at": epoch_to_iso(r["updated_at"]),
                }
                for r in rows
            ],
        }

    def get_track(self, actor: dict, sn: str, ua_id: str, limit: int = 300):
        is_admin = actor["role"] in ("admin", "superadmin")
        lim = max(1, min(1000, limit))
        with DB_LOCK:
            if is_admin:
                rows = self.conn.execute(
                    "SELECT lat, lon, alt, speed, rssi, server_ts FROM records "
                    "WHERE detector_sn = ? AND ua_id = ? ORDER BY server_ts DESC LIMIT ?",
                    (sn.strip().upper(), ua_id.strip(), lim),
                ).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT lat, lon, alt, speed, rssi, server_ts FROM records "
                    "WHERE account_id = ? AND detector_sn = ? AND ua_id = ? ORDER BY server_ts DESC LIMIT ?",
                    (actor["account_id"], sn.strip().upper(), ua_id.strip(), lim),
                ).fetchall()
        pts = [
            {
                "lat": r["lat"],
                "lon": r["lon"],
                "alt": r["alt"],
                "speed": r["speed"],
                "rssi": r["rssi"],
                "server_ts": epoch_to_iso(r["server_ts"]),
            }
            for r in reversed(rows)
            if r["lat"] is not None and r["lon"] is not None
        ]
        return {"points": pts}

    def list_devices(self, actor: dict):
        now = time.time()
        is_admin = actor["role"] in ("admin", "superadmin")
        with DB_LOCK:
            if is_admin:
                dets = self.conn.execute("SELECT * FROM detectors ORDER BY last_seen DESC").fetchall()
            else:
                dets = self.conn.execute(
                    "SELECT * FROM detectors WHERE account_id = ? ORDER BY last_seen DESC",
                    (actor["account_id"],),
                ).fetchall()
        return {
            "devices": [
                {
                    "sn": d["sn"],
                    "name": d["name"] or "",
                    "model": d["model"] or "H589",
                    "lat": d["lat"],
                    "lon": d["lon"],
                    "battery": d["battery"],
                    "online": (now - d["last_seen"]) <= ONLINE_SECONDS,
                    "last_seen_at": epoch_to_iso(d["last_seen"]),
                }
                for d in dets
            ]
        }

    def update_device(self, sn: str, patch: dict):
        sn_clean = sn.strip().upper()
        name = patch.get("name") or patch.get("alias")
        with DB_LOCK:
            row = self.conn.execute("SELECT sn FROM detectors WHERE sn = ?", (sn_clean,)).fetchone()
            if not row:
                return False
            if name is not None:
                self.conn.execute("UPDATE detectors SET name = ? WHERE sn = ?", (str(name), sn_clean))
                self.conn.commit()
            return True

    def delete_device(self, sn: str):
        sn_clean = sn.strip().upper()
        with DB_LOCK:
            cur = self.conn.execute("DELETE FROM detectors WHERE sn = ?", (sn_clean,))
            self.conn.commit()
            return cur.rowcount > 0


STORE = None


class RidHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        sys.stdout.write(f"[{utc_now_iso()}] {self.client_address[0]} {format % args}\n")
        sys.stdout.flush()

    def _send_json(self, code: int, payload: dict):
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, x-token, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            length = 0
        if length <= 0 or length > 2 * 1024 * 1024:
            return {}
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            val = json.loads(raw)
            return val if isinstance(val, dict) else {}
        except Exception:
            return {}

    def _token(self) -> str:
        t = self.headers.get("x-token") or ""
        if not t:
            auth = self.headers.get("Authorization") or ""
            if auth.lower().startswith("bearer "):
                t = auth[7:].strip()
        return t.strip()

    def do_OPTIONS(self):
        self._send_json(200, {"ok": True})

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_PUT(self):
        self._dispatch("PUT")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def _dispatch(self, method: str):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}

        if path in ("/", "/health", f"{API_PREFIX}/health"):
            return self._send_json(
                200,
                {"status": "ok", "time": utc_now_iso(), "version": VERSION},
            )

        if path == f"{API_PREFIX}/auth/login" and method == "POST":
            body = self._read_json()
            u = str(body.get("username") or "").strip()
            p = str(body.get("password") or "")
            ct = str(body.get("client_type") or "web")
            res, err = STORE.authenticate(u, p, ct)
            if err:
                return self._send_json(401, {"code": 10400, "message": "用户名或密码错误"})
            return self._send_json(200, res)

        if path == f"{API_PREFIX}/auth/register" and method == "POST":
            body = self._read_json()
            res, err = STORE.register(
                body.get("username", ""),
                body.get("password", ""),
                body.get("display_name", ""),
            )
            if err:
                return self._send_json(400, {"code": 30450, "message": err})
            return self._send_json(200, res)

        actor = STORE.actor_by_token(self._token())
        if not actor:
            return self._send_json(401, {"code": 10401, "message": "未登录或登录已过期"})

        if path == f"{API_PREFIX}/auth/me" and method == "GET":
            return self._send_json(200, actor)

        if path.startswith(f"{API_PREFIX}/devices/") and path.endswith("/heartbeat") and method == "POST":
            parts = path.split("/")
            if len(parts) < 5 or not parts[3]:
                return self._send_json(400, {"code": 20400, "message": "缺少设备 SN"})
            body = self._read_json()
            return self._send_json(200, STORE.upsert_heartbeat(parts[3], actor, body))

        if path == f"{API_PREFIX}/rid/upload" and method == "POST":
            body = self._read_json()
            res, err = STORE.upload_rid_batch(actor, body)
            if err:
                return self._send_json(400, {"code": 20400, "message": "缺少上报记录"})
            return self._send_json(200, res)

        if path == f"{API_PREFIX}/map/snapshot" and method == "GET":
            aging = int(qs.get("aging_minutes", "30"))
            return self._send_json(200, STORE.map_snapshot(actor, aging))

        if path == f"{API_PREFIX}/records" and method == "GET":
            page = int(qs.get("page", "1"))
            page_size = int(qs.get("page_size", "20"))
            return self._send_json(
                200,
                STORE.list_records(actor, page, page_size, qs.get("sn"), qs.get("ua_id")),
            )

        if path == f"{API_PREFIX}/track" and method == "GET":
            sn = qs.get("sn")
            ua_id = qs.get("ua_id")
            if not sn or not ua_id:
                return self._send_json(400, {"code": 20400, "message": "缺少 sn 或 ua_id"})
            limit = int(qs.get("limit", "300"))
            return self._send_json(200, STORE.get_track(actor, sn, ua_id, limit))

        if path == f"{API_PREFIX}/devices" and method == "GET":
            return self._send_json(200, STORE.list_devices(actor))

        if path == f"{API_PREFIX}/devices" and method == "POST":
            body = self._read_json()
            sn = str(body.get("sn") or "").strip().upper()
            if not sn:
                return self._send_json(400, {"code": 20400, "message": "缺少 sn"})
            STORE.upsert_heartbeat(sn, actor, body)
            return self._send_json(200, {"ok": True, "sn": sn})

        if path.startswith(f"{API_PREFIX}/devices/") and method == "PUT":
            sn = path.split("/")[3]
            if STORE.update_device(sn, self._read_json()):
                return self._send_json(200, {"ok": True, "sn": sn})
            return self._send_json(404, {"code": 30404, "message": "设备不存在"})

        if path.startswith(f"{API_PREFIX}/devices/") and method == "DELETE":
            sn = path.split("/")[3]
            if STORE.delete_device(sn):
                return self._send_json(200, {"ok": True})
            return self._send_json(404, {"code": 30404, "message": "设备不存在"})

        return self._send_json(404, {"code": 20400, "message": "未知接口"})


def main():
    global STORE
    STORE = Store(DB_PATH)
    ports = [int(p.strip()) for p in PORTS_ENV.split(",") if p.strip()]
    servers = []
    for port in ports:
        srv = ThreadingHTTPServer(("0.0.0.0", port), RidHandler)
        srv.daemon_threads = True
        servers.append(srv)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        print(f"FindRID server listening on 0.0.0.0:{port} (db={DB_PATH})", flush=True)

    stop_ev = threading.Event()

    def _sig(_signum, _frame):
        stop_ev.set()

    signal.signal(signal.SIGTERM, _sig)
    signal.signal(signal.SIGINT, _sig)
    while not stop_ev.is_set():
        stop_ev.wait(1.0)
    for srv in servers:
        srv.shutdown()


if __name__ == "__main__":
    main()
