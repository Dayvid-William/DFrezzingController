import json
import time
from pathlib import Path
from typing import Any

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
from schemas import AcCapabilities, AcCommand, AcStatus, HisenseSession

logger = get_logger("adapter.hisense")

CLOUD_PROPAGATION_GRACE_SECONDS = 25.0
DUMP_DIR = Path(__file__).resolve().parent.parent / "dump"


class HisenseAdapter(BaseAcAdapter[HisenseSession]):
    def __init__(self) -> None:
        self.client: ConnectLifeApi | None = None
        self._last_status: AcStatus | None = None
        self._pending_fields: dict[str, tuple[object, float]] = {}
        self._cached_dump: dict[str, Any] | None = None
        self._cached_capabilities: AcCapabilities | None = None

    def _require_device(self) -> tuple[ConnectLifeApi, ConnectLifeAppliance]:
        if not self.client:
            raise HTTPException(status_code=401, detail="Sessão Hisense não inicializada.")
        if not self.client.appliances:
            raise HTTPException(status_code=404, detail="Nenhum aparelho Hisense encontrado.")
        return self.client, self.client.appliances[0]

    @staticmethod
    def _load_dump_for_device(device: ConnectLifeAppliance) -> dict[str, Any] | None:
        if not DUMP_DIR.exists() or not DUMP_DIR.is_dir():
            logger.warning("Diretório de dump não encontrado em %s", DUMP_DIR)
            return None

        type_code = str(
            getattr(device, "device_type_code", None)
            or getattr(device, "deviceTypeCode", None)
            or ""
        ).strip()
        feature_code = str(
            getattr(device, "device_feature_code", None)
            or getattr(device, "deviceFeatureCode", None)
            or ""
        ).strip()

        candidate_files: list[Path] = []
        if type_code and feature_code:
            candidate_files.append(DUMP_DIR / f"{type_code}-{feature_code}.json")

        for path in candidate_files:
            if path.is_file():
                try:
                    with path.open("r", encoding="utf-8") as fp:
                        data = json.load(fp)
                    if isinstance(data, dict):
                        logger.info("Dump carregado no login: arquivo=%s", path.name)
                        return data
                except Exception as exc:
                    logger.warning("Falha ao ler dump %s: %s", path.name, exc)

        for path in sorted(DUMP_DIR.glob("*.json")):
            try:
                with path.open("r", encoding="utf-8") as fp:
                    data = json.load(fp)
                if isinstance(data, dict):
                    logger.info("Dump fallback carregado no login: arquivo=%s", path.name)
                    return data
            except Exception as exc:
                logger.warning("Falha ao ler dump %s: %s", path.name, exc)

        logger.warning("Nenhum arquivo de dump válido encontrado em %s", DUMP_DIR)
        return None

    def _resolve_capabilities_once(self, device: ConnectLifeAppliance) -> AcCapabilities:
        if self._cached_capabilities is not None:
            return self._cached_capabilities

        dump_data = self._load_dump_for_device(device)
        self._cached_dump = dump_data
        capabilities = HisenseMapper.build_capabilities_from_dump(
            dump_data=dump_data,
            live_status=device.status_list,
        )
        self._cached_capabilities = capabilities
        logger.info(
            "Capabilities resolvidas no login — device=%s modes=%s swing=%s eco=%s sleep=%s",
            device.device_nickname,
            [m.value for m in capabilities.modes],
            capabilities.swing,
            capabilities.eco,
            capabilities.sleep,
        )
        return capabilities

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
    def _validate_command_against_capabilities(status: AcStatus, command: AcCommand) -> None:
        caps = status.capabilities

        if command.mode is not None and command.mode not in caps.modes:
            logger.warning(
                "Comando bloqueado — modo '%s' não suportado (suportados: %s)",
                command.mode.value,
                [m.value for m in caps.modes],
            )
            raise HTTPException(
                status_code=400,
                detail=f"Modo '{command.mode.value}' não suportado por este aparelho.",
            )

        if command.fanSpeed is not None and command.fanSpeed not in caps.fanSpeeds:
            logger.warning(
                "Comando bloqueado — velocidade '%s' não suportada (suportados: %s)",
                command.fanSpeed.value,
                [f.value for f in caps.fanSpeeds],
            )
            raise HTTPException(
                status_code=400,
                detail=f"Velocidade '{command.fanSpeed.value}' não suportada por este aparelho.",
            )

        if command.swing is not None and not caps.swing:
            logger.warning("Comando bloqueado — swing não suportado por este aparelho")
            raise HTTPException(
                status_code=400,
                detail="Oscilação de aletas não suportada por este aparelho.",
            )

        if command.eco is not None and not caps.eco:
            logger.warning("Comando bloqueado — eco não suportado por este aparelho")
            raise HTTPException(
                status_code=400,
                detail="Modo Eco não suportado por este aparelho.",
            )

        if command.sleep is not None and not caps.sleep:
            logger.warning("Comando bloqueado — sleep não suportado por este aparelho")
            raise HTTPException(
                status_code=400,
                detail="Modo Dormir não suportado por este aparelho.",
            )

    @staticmethod
    def _extract_command_updates(base: AcStatus, command: AcCommand) -> dict[str, object]:
        cmd_data = command.model_dump(exclude_none=True)
        model_fields = type(base).model_fields
        caps = base.capabilities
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
            if cmd_key == "swing" and not caps.swing:
                continue
            if cmd_key == "eco" and not caps.eco:
                continue
            if cmd_key == "sleep" and not caps.sleep:
                continue
            if cmd_key == "mode" and value not in caps.modes:
                continue
            if cmd_key in ("fanSpeed", "fan_speed") and value not in caps.fanSpeeds:
                continue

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

    def _map_appliance_status(self, device: ConnectLifeAppliance) -> AcStatus:
        capabilities = self._resolve_capabilities_once(device)
        status = HisenseMapper.to_status(
            device.device_nickname,
            device.status_list,
            dump_data=self._cached_dump,
        )
        return status.model_copy(update={"capabilities": capabilities})

    async def login(self, email: str, password: str) -> HisenseSession:
        logger.info("Iniciando login Hisense")
        self.client = ConnectLifeApi(email, password)
        self._pending_fields.clear()
        self._cached_dump = None
        self._cached_capabilities = None
        try:
            with measure_step("hisense_cloud_login"):
                await self.client.login()
            with measure_step("hisense_cloud_appliances"):
                await self.client.get_appliances()
        except LifeConnectError as exc:
            self.client = None
            raise self._handle_connectlife_error(exc, "login") from exc

        _, device = self._require_device()
        self._last_status = self._map_appliance_status(device)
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
        raw_status = self._map_appliance_status(refreshed)
        resolved_status = self._apply_pending_fields(raw_status)
        self._last_status = resolved_status
        return resolved_status

    async def send_command(self, command: AcCommand) -> AcStatus:
        client, device = self._require_device()
        current_status = self._last_status or await self.get_status()
        self._validate_command_against_capabilities(current_status, command)

        current_unit = (
                           current_status.tempUnit
                           if current_status.tempUnit is not None
                           else HisenseMapper.parse_temp_unit(device.status_list.get(HisenseProperty.TEMP_TYPE))
                       ) or TempUnit.CELSIUS
        payload = HisenseMapper.to_vendor_payload(command, current_unit=current_unit)

        if payload:
            try:
                with measure_step("hisense_cloud_update"):
                    await client.update_appliance(device.puid, payload)
            except LifeConnectError as exc:
                raise self._handle_connectlife_error(exc, "send_command") from exc

        updates = self._extract_command_updates(current_status, command)
        if updates:
            self._register_pending_updates(updates)
            current_status = current_status.model_copy(update=updates)
            self._last_status = current_status
        return current_status