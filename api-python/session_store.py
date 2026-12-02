import json
from typing import Any, get_args

import keyring
from keyring.errors import PasswordDeleteError

import schemas  # noqa: F401 — garante que subclasses de BaseSession estejam registradas
from config import get_logger
from enums import Brand
from schemas import BaseSession

logger = get_logger("session_store")

SERVICE_NAME = "DFrezzingController"
SECRET_ENTRY = "active_device_session"
WINDOWS_CRED_MAX_BYTES = 2560  # Limite nativo do CredWriteW (UTF-16LE)


def _resolve_session_model(data: dict[str, Any]) -> BaseSession:
    raw_brand = data.get("brand")
    if raw_brand is not None:
        try:
            target_brand = Brand(raw_brand)
            for subclass in BaseSession.__subclasses__():
                brand_field = subclass.model_fields.get("brand")
                if not brand_field:
                    continue
                if brand_field.default == target_brand or target_brand in get_args(brand_field.annotation):
                    return subclass.model_validate(data)
        except ValueError:
            pass

    return BaseSession.model_validate(data)


class KeyringSessionManager:
    def save(self, session: BaseSession) -> None:
        payload = session.model_dump_json()
        encoded_size = len(payload.encode("utf-16-le"))
        if encoded_size > WINDOWS_CRED_MAX_BYTES:
            raise ValueError(
                f"Dump da sessão excede o limite do Windows Credential Manager ({encoded_size}/{WINDOWS_CRED_MAX_BYTES} bytes)."
            )

        keyring.set_password(SERVICE_NAME, SECRET_ENTRY, payload)

    def load(self) -> BaseSession | None:
        raw_secret = keyring.get_password(SERVICE_NAME, SECRET_ENTRY)
        if not raw_secret:
            return None

        try:
            data = json.loads(raw_secret)
            return _resolve_session_model(data)
        except Exception as exc:
            logger.warning("Sessão inválida no cofre do Windows (%s) — limpando registro", type(exc).__name__)
            self.clear()
            return None

    def clear(self) -> None:
        try:
            keyring.delete_password(SERVICE_NAME, SECRET_ENTRY)
        except PasswordDeleteError:
            pass