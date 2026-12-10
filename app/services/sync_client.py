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
        if data.get("teacher_login"):
            self.db.set_setting("teacher_login", str(data.get("teacher_login") or ""))
        if data.get("teacher_name"):
            self.db.set_setting("teacher_name", str(data.get("teacher_name") or ""))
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

    def login(self, login: str, access_key: str) -> dict[str, Any]:
        with self._client() as client:
            resp = client.post(
                "/v1/access/login",
                json={
                    "login": login.strip(),
                    "access_key": access_key.strip(),
                    "device_id": self.device_id,
                    "device_label": self.device_label,
                },
            )
        if resp.status_code >= 400:
            raise SyncError(self._err(resp), resp.status_code)
        data = resp.json()
        key = str(data.get("access_key") or access_key)
        if data.get("session_token"):
            return self._apply_active_session(key, data)
        raise SyncError(data.get("message") or "Не удалось войти")

    def drop_local_online(self) -> None:
        """Сессия на сервере уже недействительна: гасим онлайн только на этом компьютере."""
        self.db.set_setting("session_token", "")
        self.db.set_setting("device_token", "")
        self.db.set_setting("online_enabled", "0")
        self.db.set_setting("pending_device_auth", "0")

    def refresh_session(self) -> dict[str, Any]:
        """Новый токен, если компьютер ещё в списке устройств. Отвязанный не регистрирует заново."""
        key = (self.db.get_setting("access_key") or "").strip()
        if not key:
            self.drop_local_online()
            raise SyncError("Сессия закончилась. Войдите заново.", 401)
        with self._client() as client:
            resp = client.post(
                "/v1/access/refresh",
                json={
                    "access_key": key,
                    "device_id": self.device_id,
                    "device_label": self.device_label,
                },
            )
        if resp.status_code >= 400:
            self.drop_local_online()
            raise SyncError(self._err(resp), resp.status_code)
        data = resp.json()
        if data.get("session_token"):
            return self._apply_active_session(key, data)
        self.drop_local_online()
        raise SyncError(data.get("message") or "Сессия не продлена", 401)

    def probe_session(self) -> dict[str, Any]:
        """Узнать, не отвязал ли админ этот компьютер. Сеть недоступна — онлайн не гасим."""
        if not self.online_enabled:
            return {"online": False}
        token = self.db.get_setting("session_token")
        try:
            with self._client() as client:
                resp = client.get(
                    "/v1/access/session",
                    headers={"Authorization": f"Bearer {token}"},
                )
        except Exception:
            return {"online": True, "checked": False}
        if resp.status_code < 400:
            return {"online": True, "checked": True}
        if resp.status_code != 401:
            return {"online": True, "checked": False}
        detail = self._err(resp)
        folded = detail.casefold()
        if "отвязано" in folded or "отозван" in folded:
            self.drop_local_online()
            return {"online": False, "checked": True, "detail": detail}
        try:
            self.refresh_session()
        except SyncError as exc:
            return {"online": False, "checked": True, "detail": str(exc)}
        except Exception:
            return {"online": True, "checked": False}
        return {"online": True, "checked": True}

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
        if token:
            return token
        if self.db.get_setting("access_key"):
            data = self.refresh_session()
            if not data.get("session_token"):
                raise SyncError(data.get("message") or "Нет сессии")
            return data["session_token"]
        raise SyncError("Онлайн не активирован. Войдите по логину и ключу.")

    def sync_now(self) -> dict[str, Any]:
        token = self.ensure_session()
        local_rev = int(self.db.get_setting("sync_revision", "0") or "0")
        payload = self.db.export_snapshot()
        headers = {"Authorization": f"Bearer {token}"}

        with self._client() as client:
            # сначала забираем серверное
            pull = client.get("/v1/sync", headers=headers)
            if pull.status_code == 401:
                detail = self._err(pull)
                folded = detail.casefold()
                if "отвязано" in folded or "отозван" in folded:
                    self.drop_local_online()
                    raise SyncError(detail, 401)
                refreshed = self.refresh_session()
                token = refreshed["session_token"]
                headers = {"Authorization": f"Bearer {token}"}
                pull = client.get("/v1/sync", headers=headers)
            if pull.status_code >= 400:
                raise SyncError(self._err(pull), pull.status_code)
            remote = pull.json()

            remote_rev = int(remote.get("revision") or 0)
            remote_payload = remote.get("payload")
            owner = self.db.local_owner()
            if (
                remote_payload
                and remote_rev > local_rev
                and str(remote.get("updated_by_device") or "") == "admin"
            ):
                self.db.set_setting("admin_hold", "1")
                return {
                    "status": "admin_changes",
                    "revision": remote_rev,
                    "message": (
                        "Администратор изменил состав. Принять его изменения?\n"
                        "Если нет, данные останутся на этом компьютере, "
                        "но ваши правки на сервер не уйдут, пока вы не согласитесь."
                    ),
                }

            # если сервер новее — сначала применяем, потом пушим локальное объединение last-write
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
            if result.get("status") == "pending_approval":
                self.db.set_setting("pending_sync", "1")
                self.db.set_setting("sync_notice_id", "")
                return {
                    "status": "pending_approval",
                    "proposal_id": result.get("proposal_id"),
                    "revision": result.get("revision"),
                    "message": result.get("message")
                    or "Изменения отправлены. Они синхронизируются после подтверждения администратора.",
                }
            self.db.set_setting("pending_sync", "0")
            if result.get("conflict"):
                # сервер отдал свой снимок — принимаем
                self.db.import_snapshot(result["payload"], owner.id)
                self.db.set_setting("sync_revision", str(result["revision"]))
                return {"status": "conflict_resolved", **result}

            self.db.set_setting("sync_revision", str(result["revision"]))
            return {"status": "ok", **result}

    def accept_admin_changes(self) -> dict[str, Any]:
        """Забрать снимок, который изменил администратор, и только потом можно слать свои правки."""
        token = self.ensure_session()
        with self._client() as client:
            resp = client.get("/v1/sync", headers={"Authorization": f"Bearer {token}"})
        if resp.status_code >= 400:
            raise SyncError(self._err(resp), resp.status_code)
        remote = resp.json()
        if str(remote.get("updated_by_device") or "") != "admin":
            raise SyncError("Нет новых изменений от администратора")
        payload = remote.get("payload")
        if not payload:
            raise SyncError("На сервере пустой снимок")
        self.db.import_snapshot(payload, self.db.local_owner().id)
        self.db.set_setting("sync_revision", str(remote.get("revision") or 0))
        self.db.set_setting("pending_sync", "0")
        self.db.set_setting("admin_hold", "0")
        return {
            "status": "accepted_admin",
            "revision": remote.get("revision"),
            "message": "Изменения администратора приняты. Теперь можно синхронизировать свои правки.",
        }

    def proposal_status(self) -> dict[str, Any]:
        """Ждёт ли заявка решения и нужно ли один раз сказать, синхронизировалась ли она."""
        if not self.online_enabled:
            return {"status": "offline", "notify": False, "message": ""}
        token = self.ensure_session()
        with self._client() as client:
            resp = client.get(
                "/v1/sync/proposal",
                headers={"Authorization": f"Bearer {token}"},
            )
        if resp.status_code >= 400:
            detail = self._err(resp)
            folded = detail.casefold()
            if resp.status_code == 401 and ("отвязано" in folded or "отозван" in folded):
                self.drop_local_online()
            raise SyncError(detail, resp.status_code)
        data = resp.json()
        status = data.get("status")
        if status == "pending_approval":
            self.db.set_setting("pending_sync", "1")
        else:
            self.db.set_setting("pending_sync", "0")
        remote_rev = int(data.get("revision") or 0)
        local_rev = int(self.db.get_setting("sync_revision", "0") or "0")
        if remote_rev > local_rev and str(data.get("updated_by_device") or "") == "admin":
            seen = self.db.get_setting("admin_notice_rev") or ""
            data["status"] = "admin_changes"
            self.db.set_setting("admin_hold", "1")
            data["message"] = (
                "Администратор изменил состав. Принять его изменения?\n"
                "Если нет, данные останутся на этом компьютере, "
                "но ваши правки на сервер не уйдут, пока вы не согласитесь."
            )
            data["notify"] = str(remote_rev) != seen
            if data["notify"]:
                self.db.set_setting("admin_notice_rev", str(remote_rev))
            return data
        if status == "accepted":
            remote_rev = int(data.get("revision") or 0)
            local_rev = int(self.db.get_setting("sync_revision", "0") or "0")
            if remote_rev > local_rev:
                self._pull_accepted_snapshot(token, remote_rev)
        elif data.get("revision") is not None and status != "pending_approval":
            self.db.set_setting("sync_revision", str(data["revision"]))
        pid = str(data.get("proposal_id") or "")
        seen = self.db.get_setting("sync_notice_id") or ""
        data["notify"] = status in ("accepted", "rejected") and bool(pid) and pid != seen
        if data["notify"]:
            self.db.set_setting("sync_notice_id", pid)
        return data

    def _pull_accepted_snapshot(self, token: str, fallback_rev: int) -> None:
        with self._client() as client:
            pull = client.get("/v1/sync", headers={"Authorization": f"Bearer {token}"})
        if pull.status_code >= 400:
            return
        remote = pull.json()
        if remote.get("payload"):
            self.db.import_snapshot(remote["payload"], self.db.local_owner().id)
        self.db.set_setting("sync_revision", str(remote.get("revision") or fallback_rev))

    @staticmethod
    def _err(resp: httpx.Response) -> str:
        try:
            data = resp.json()
            return str(data.get("detail") or data)
        except Exception:
            return resp.text or f"HTTP {resp.status_code}"
