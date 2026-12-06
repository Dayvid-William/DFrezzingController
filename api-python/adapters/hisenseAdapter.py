import time

from connectlife.api import (
    ConnectLifeApi,
    LifeConnectAuthError,
    LifeConnectError,
    LifeConnectTermsNotAcceptedError,
)
from connectlife.appliance import ConnectLifeAppliance
from fastapi import HTTPException

from adapters.baseAdapter import BaseAcAdapter
from config.logging import get_logger
from config.timing import measure_step
from enums import HisenseProperty, TempUnit
from mappers import HisenseMapper
from schemas import AcCommand, AcStatus, HisenseSession

logger = get_logger("adapter.hisense")

CLOUD_PROPAGATION_GRACE_SECONDS = 25.0


class HisenseAdapter(BaseAcAdapter[HisenseSession]):
    def __init__(self) -> None:
        self.client: ConnectLifeApi | None = None
        self._last_status: AcStatus | None = None
        self._pending_fields: dict[str, tuple[object, float]] = {}

    def _require_device(self) -> tuple[ConnectLifeApi, ConnectLifeAppliance]:
        if not self.client:
            raise HTTPException(status_code=401, detail="Sessão Hisense não inicializada.")
        if not self.client.appliances:
            raise HTTPException(status_code=404, detail="Nenhum aparelho Hisense encontrado.")
        return self.client, self.client.appliances[0]

    @staticmethod
    def _handle_connectlife_error(exc: Exception, context: str) -> HTTPException:
        if isinstance(exc, LifeConnectAuthError):
            logger.warning("Falha de autenticação Hisense (%s): %s", context, exc)
            return HTTPException(
                status_code=401,
                detail="Credenciais Hisense inválidas. Verifique seu e-mail e senha.",
            )
        if isinstance(exc, LifeConnectTermsNotAcceptedError):
            logger.warning("Termos ConnectLife não aceitos (%s): %s", context, exc)
            return HTTPException(
                status_code=403,
                detail="Termos de uso ConnectLife não aceitos na conta Hisense.",
            )
        logger.error("Erro na nuvem Hisense (%s): %s", context, exc)
        return HTTPException(
            status_code=502,
            detail="Erro de comunicação com a nuvem Hisense.",
        )

    @staticmethod
    def _extract_command_updates(base: AcStatus, command: AcCommand) -> dict[str, object]:
        cmd_data = command.model_dump(exclude_none=True)
        model_fields = type(base).model_fields
        updates: dict[str, object] = {}

        field_aliases: dict[str, tuple[str, ...]] = {
            "power": ("power",),
            "mode": ("mode",),
            "targetTemp": ("targetTemp", "target_temp"),
            "target_temp": ("targetTemp", "target_temp"),
            "fanSpeed": ("fanSpeed", "fan_speed"),
            "fan_speed": ("fanSpeed", "fan_speed"),
            "swing": ("swing",),
            "eco": ("eco",),
            "sleep": ("sleep",),
            "tempUnit": ("tempUnit", "temp_unit"),
            "temp_unit": ("tempUnit", "temp_unit"),
        }

        for cmd_key, value in cmd_data.items():
            for candidate in field_aliases.get(cmd_key, (cmd_key,)):
                if candidate in model_fields:
                    updates[candidate] = value
                    break

        return updates

    def _register_pending_updates(self, updates: dict[str, object]) -> None:
        expires_at = time.monotonic() + CLOUD_PROPAGATION_GRACE_SECONDS
        for field_name, value in updates.items():
            self._pending_fields[field_name] = (value, expires_at)

    def _apply_pending_fields(self, status: AcStatus) -> AcStatus:
        if not self._pending_fields:
            return status

        now = time.monotonic()
        overrides: dict[str, object] = {}

        for field_name, (expected_value, expires_at) in list(self._pending_fields.items()):
            actual_value = getattr(status, field_name, None)
            if actual_value == expected_value or now >= expires_at:
                del self._pending_fields[field_name]
            else:
                overrides[field_name] = expected_value

        return status.model_copy(update=overrides) if overrides else status

    async def login(self, email: str, password: str) -> HisenseSession:
        logger.info("Iniciando login Hisense")
        self.client = ConnectLifeApi(email, password)
        self._pending_fields.clear()
        try:
            with measure_step("hisense_cloud_login"):
                await self.client.login()
            with measure_step("hisense_cloud_appliances"):
                await self.client.get_appliances()
        except LifeConnectError as exc:
            self.client = None
            raise self._handle_connectlife_error(exc, "login") from exc

        _, device = self._require_device()
        self._last_status = HisenseMapper.to_status(device.device_nickname, device.status_list)
        logger.info("Login Hisense OK — device=%s", device.device_nickname)

        return HisenseSession(
            email=email,
            password=password,
            device_id=device.puid,
            device_name=device.device_nickname,
        )

    async def restore(self, session: HisenseSession) -> None:
        await self.login(session.email, session.password)

    async def get_status(self, force: bool = False) -> AcStatus:
        if force:
            self._pending_fields.clear()

        client, _ = self._require_device()
        try:
            with measure_step("hisense_cloud_get_status"):
                await client.get_appliances()
        except LifeConnectError as exc:
            raise self._handle_connectlife_error(exc, "get_status") from exc

        _, refreshed = self._require_device()
        raw_status = HisenseMapper.to_status(refreshed.device_nickname, refreshed.status_list)
        resolved_status = self._apply_pending_fields(raw_status)
        self._last_status = resolved_status
        return resolved_status

    async def send_command(self, command: AcCommand) -> AcStatus:
        client, device = self._require_device()
        current_unit = (
            self._last_status.tempUnit
            if self._last_status is not None and self._last_status.tempUnit is not None
            else HisenseMapper.parse_temp_unit(device.status_list.get(HisenseProperty.TEMP_TYPE))
        ) or TempUnit.CELSIUS
        payload = HisenseMapper.to_vendor_payload(command, current_unit=current_unit)

        if payload:
            try:
                with measure_step("hisense_cloud_update"):
                    await client.update_appliance(device.puid, payload)
            except LifeConnectError as exc:
                raise self._handle_connectlife_error(exc, "send_command") from exc

        if self._last_status is not None:
            updates = self._extract_command_updates(self._last_status, command)
            if updates:
                self._register_pending_updates(updates)
                self._last_status = self._last_status.model_copy(update=updates)
            return self._last_status

        status = await self.get_status()
        updates = self._extract_command_updates(status, command)
        if updates:
            self._register_pending_updates(updates)
            status = status.model_copy(update=updates)
            self._last_status = status
        return status