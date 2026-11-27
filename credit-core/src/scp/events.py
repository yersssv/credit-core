import hashlib
import hmac
import json
import logging

import httpx

from scp.config import settings

log = logging.getLogger("scp.events")
subscribers = []


def subscribe(fn):
    subscribers.append(fn)


def clear_subscribers():
    subscribers.clear()


def publish(event):
    for fn in list(subscribers):
        try:
            fn(event)
        except Exception:
            log.exception("subscriber failed")


def sign(body, secret):
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def send_webhook(event):
    if not settings.webhook_url:
        return
    body = json.dumps(event, ensure_ascii=False, default=str).encode()
    headers = {"Content-Type": "application/json"}
    if settings.webhook_secret:
        headers["X-SCP-Signature"] = "sha256=" + sign(body, settings.webhook_secret)
    try:
        httpx.post(settings.webhook_url, content=body, headers=headers, timeout=5.0)
    except httpx.HTTPError:
        log.warning("webhook failed for %s", event.get("application_id"))


def install_default_subscribers():
    if settings.webhook_url and send_webhook not in subscribers:
        subscribe(send_webhook)
