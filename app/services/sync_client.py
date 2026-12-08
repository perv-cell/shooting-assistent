from __future__ import annotations

import os
from typing import Any, Optional
from urllib.parse import urlparse

import httpx

from app.config import DEFAULT_SERVER_URL, get_or_create_device_id
from app.db import Database


class SyncError(Exception):
    def __init__(self, message: str, status: Optional[int] = None) -> None:
        super().__init__(message)
        self.status = status


def normalize_server_url(raw: str) -> str:
    """Привести адрес сервера к виду http(s)://host[:port]."""
    url = (raw or "").strip().rstrip("/")
    if not url:
        return ""
    if "://" not in url:
        url = "http://" + url
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Ожидается адрес вида http://host:8000")
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")


def friendly_network_error(exc: BaseException, server_url: str = "") -> str:
    text = str(exc)
    lower = text.lower()
    base = (
        "Не удалось связаться с сервером.\n"
        "Проверьте адрес и что sync-сервис запущен и доступен из сети.\n\n"
    )
    if server_url:
        base += f"Адрес: {server_url}\n\n"
    if "handshake" in lower or "ssl" in lower or "tls" in lower:
        extra = (
            "Сбой HTTPS (SSL/TLS handshake).\n"
            "Если curl у вас ходит через локальный прокси (Clash/V2Ray, "
            "https_proxy=http://127.0.0.1:…), укажите тот же прокси в окне "
            "«Онлайн» — GUI часто не видит переменные окружения терминала.\n"
            "Проверка без прокси: curl --noproxy '*' -vk https://ДОМЕН/health\n"
            "Проверка как у клиента: curl -vk https://ДОМЕН/health\n"
        )
        return base + extra + f"\nДетали: {text}"
    if "connect" in lower or "refused" in lower or "name or service" in lower:
        return (
            base
            + "Нет TCP-соединения: порт закрыт, сервис не запущен или неверный хост.\n"
            "На сервере должен быть открыт порт (часто 8000) или reverse-proxy на 80/443.\n"
            f"\nДетали: {text}"
        )
    if "timed out" in lower or "timeout" in lower:
        return (
            base
            + "Таймаут: сервер не отвечает вовремя (фаервол или сервис не слушает этот порт).\n"
            f"\nДетали: {text}"
        )
    return base + f"Детали: {text}"


class SyncClient:
    def __init__(self, db: Database) -> None:
        self.db = db

    @property
    def server_url(self) -> str:
        raw = self.db.get_setting("server_url", DEFAULT_SERVER_URL)
        try:
            return normalize_server_url(raw) or DEFAULT_SERVER_URL
        except ValueError:
            return raw.rstrip("/")

    @property
    def device_id(self) -> str:
        stored = self.db.get_setting("device_id")
        if stored:
            return stored
        value = get_or_create_device_id()
        self.db.set_setting("device_id", value)
        return value

    @property
    def device_label(self) -> str:
        label = self.db.get_setting("device_label")
        if label:
            return label
        import platform
        import socket

        label = f"{socket.gethostname()} / {platform.system()}"
        self.db.set_setting("device_label", label)
        return label

    @property
    def online_enabled(self) -> bool:
        return self.db.get_setting("online_enabled") == "1" and bool(
            self.db.get_setting("session_token")
        )

    @property
    def proxy_url(self) -> str:
        """HTTP(S)-прокси для выхода в интернет (Clash/V2Ray и т.п.)."""
        saved = (self.db.get_setting("http_proxy") or "").strip()
        if saved:
            return saved.rstrip("/")
        for key in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
            value = (os.environ.get(key) or "").strip()
            if value:
                return value.rstrip("/")
        return ""

    def _client(self) -> httpx.Client:
        proxy = self.proxy_url
        # через локальный прокси CONNECT+TLS дольше обычного connect
        timeout = (
            httpx.Timeout(30.0, connect=15.0) if proxy else httpx.Timeout(10.0, connect=5.0)
        )
        kwargs: dict[str, Any] = {
            "base_url": self.server_url,
            "timeout": timeout,
            "trust_env": not bool(proxy),
        }
        if proxy:
            kwargs["proxy"] = proxy
        return httpx.Client(**kwargs)

    def request_access(self) -> dict[str, Any]:
        with self._client() as client:
            resp = client.post(
                "/v1/access/request",
                json={"device_id": self.device_id, "device_label": self.device_label},
            )
        if resp.status_code >= 400:
            raise SyncError(resp.text, resp.status_code)
        data = resp.json()
        self.db.set_setting("pending_request_code", data["request_code"])
        return data

    def poll_request_status(self) -> dict[str, Any]:
        code = self.db.get_setting("pending_request_code")
        if not code:
            raise SyncError("Нет активной заявки")
        with self._client() as client:
            resp = client.get(
                "/v1/access/status",
                params={"request_code": code, "device_id": self.device_id},
            )
        if resp.status_code >= 400:
            raise SyncError(resp.text, resp.status_code)
        data = resp.json()
        if data.get("access_key"):
            self.db.set_setting("access_key", data["access_key"])
        return data

    def _apply_active_session(self, access_key: str, data: dict[str, Any]) -> dict[str, Any]:
        self.db.set_setting("access_key", access_key.strip())
        self.db.set_setting("session_token", data["session_token"])
        self.db.set_setting("device_token", data.get("device_token", ""))
        self.db.set_setting("online_enabled", "1")
        self.db.set_setting("license_hint", data.get("license_hint", ""))
        self.db.set_setting("pending_device_auth", "0")
        return data

    def activate_key(self, access_key: str) -> dict[str, Any]:
        with self._client() as client:
            resp = client.post(
                "/v1/access/activate",
                json={
                    "access_key": access_key.strip(),
                    "device_id": self.device_id,
                    "device_label": self.device_label,
                },
            )
        if resp.status_code >= 400:
            raise SyncError(self._err(resp), resp.status_code)
        data = resp.json()
        self.db.set_setting("access_key", access_key.strip())
        self.db.set_setting("license_hint", data.get("license_hint", ""))
        if data.get("status") == "pending_device_auth":
            self.db.set_setting("pending_device_auth", "1")
            self.db.set_setting("online_enabled", "0")
            self.db.set_setting("session_token", "")
            return data
        if data.get("session_token"):
            return self._apply_active_session(access_key, data)
        raise SyncError(data.get("message") or "Не удалось активировать ключ")

    def logout_online(self, *, clear_key: bool = False) -> dict[str, Any]:
        """Выйти из онлайн: снять устройство на сервере и очистить локальную сессию."""
        token = self.db.get_setting("session_token")
        remote: dict[str, Any] = {"ok": False}
        if token:
            try:
                with self._client() as client:
                    resp = client.post(
                        "/v1/access/logout",
                        headers={"Authorization": f"Bearer {token}"},
                    )
                if resp.status_code < 400:
                    remote = resp.json()
                else:
                    remote = {"ok": False, "detail": self._err(resp)}
            except Exception as exc:  # noqa: BLE001 — локальный выход важнее сети
                remote = {"ok": False, "detail": str(exc)}

        self.db.set_setting("session_token", "")
        self.db.set_setting("device_token", "")
        self.db.set_setting("online_enabled", "0")
        self.db.set_setting("pending_device_auth", "0")
        self.db.set_setting("pending_request_code", "")
        if clear_key:
            self.db.set_setting("access_key", "")
            self.db.set_setting("license_hint", "")
        return {"local": True, "remote": remote}

    def poll_device_auth(self) -> dict[str, Any]:
        key = self.db.get_setting("access_key")
        if not key:
            raise SyncError("Нет сохранённого ключа")
        with self._client() as client:
            resp = client.get(
                "/v1/access/device-status",
                params={"access_key": key, "device_id": self.device_id},
            )
        if resp.status_code >= 400:
            raise SyncError(self._err(resp), resp.status_code)
        data = resp.json()
        if data.get("status") == "active" and data.get("session_token"):
            return self._apply_active_session(key, data)
        if data.get("status") == "rejected":
            self.db.set_setting("pending_device_auth", "0")
            self.db.set_setting("online_enabled", "0")
        return data

    def ensure_session(self) -> str:
        token = self.db.get_setting("session_token")
        key = self.db.get_setting("access_key")
        if token:
            return token
        if key:
            data = self.activate_key(key)
            if data.get("status") == "pending_device_auth":
                raise SyncError(
                    "Это устройство ещё не разрешено администратором в Telegram"
                )
            if not data.get("session_token"):
                raise SyncError(data.get("message") or "Нет сессии")
            return data["session_token"]
        raise SyncError("Онлайн не активирован — нет ключа")

    def sync_now(self) -> dict[str, Any]:
        token = self.ensure_session()
        local_rev = int(self.db.get_setting("sync_revision", "0") or "0")
        payload = self.db.export_snapshot()
        headers = {"Authorization": f"Bearer {token}"}

        with self._client() as client:
            # сначала забираем серверное
            pull = client.get("/v1/sync", headers=headers)
            if pull.status_code == 401 and self.db.get_setting("access_key"):
                activated = self.activate_key(self.db.get_setting("access_key"))
                if activated.get("status") == "pending_device_auth":
                    raise SyncError(
                        "Устройство не разрешено администратором. Подтвердите в Telegram."
                    )
                token = activated["session_token"]
                headers = {"Authorization": f"Bearer {token}"}
                pull = client.get("/v1/sync", headers=headers)
            if pull.status_code >= 400:
                raise SyncError(self._err(pull), pull.status_code)
            remote = pull.json()

            remote_rev = int(remote.get("revision") or 0)
            remote_payload = remote.get("payload")

            # если сервер новее — сначала применяем, потом пушим локальное объединение last-write
            owner = self.db.local_owner()
            if remote_payload and remote_rev > local_rev:
                # сервер новее: берём сервер как базу (LWW по ревизии)
                self.db.import_snapshot(remote_payload, owner.id)
                local_rev = remote_rev
                self.db.set_setting("sync_revision", str(local_rev))
                payload = self.db.export_snapshot()

            push = client.put(
                "/v1/sync",
                headers=headers,
                json={"revision": local_rev, "payload": payload},
            )
            if push.status_code >= 400:
                raise SyncError(self._err(push), push.status_code)
            result = push.json()
            if result.get("conflict"):
                # сервер отдал свой снимок — принимаем
                self.db.import_snapshot(result["payload"], owner.id)
                self.db.set_setting("sync_revision", str(result["revision"]))
                return {"status": "conflict_resolved", **result}

            self.db.set_setting("sync_revision", str(result["revision"]))
            return {"status": "ok", **result}

    @staticmethod
    def _err(resp: httpx.Response) -> str:
        try:
            data = resp.json()
            return str(data.get("detail") or data)
        except Exception:
            return resp.text or f"HTTP {resp.status_code}"
