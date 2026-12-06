import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

from fastapi import HTTPException
from msmart.cloud import CloudError, NetHomePlusCloud, SmartHomeCloud
from msmart.device import AirConditioner as MideaAC
from msmart.discover import Discover
from msmart.lan import AuthenticationError, Security

from adapters.baseAdapter import BaseAcAdapter
from config.logging import get_logger
from config.session import SessionManager
from config.timing import measure_step
from enums import MIDEA_AC_DEVICE_TYPE, MIDEA_PORT
from mappers import MideaMapper
from schemas import AcCommand, AcStatus, MideaSession

T = TypeVar("T")
logger = get_logger("adapter.midea")

LAN_PROPAGATION_GRACE_SECONDS = 8.0


class MideaAdapter(BaseAcAdapter[MideaSession]):
    def __init__(self, session_manager: SessionManager) -> None:
        self.session_manager = session_manager
        self.device: MideaAC | None = None
        self.session: MideaSession | None = None
        self._state_loaded: bool = False
        self._pending_fields: dict[str, tuple[object, float]] = {}

    def _require_device(self) -> tuple[MideaAC, MideaSession]:
        if not self.device or not self.session:
            raise HTTPException(status_code=401, detail="Sessão Midea não inicializada.")
        return self.device, self.session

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
        expires_at = time.monotonic() + LAN_PROPAGATION_GRACE_SECONDS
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

    async def _discover_ip(self, device_id: int) -> str:
        try:
            with measure_step("midea_udp_discover"):
                discovered = await Discover.discover(auto_connect=False)
        except OSError as exc:
            logger.error("Erro na descoberta UDP Midea: %s", exc)
            raise HTTPException(
                status_code=502,
                detail="Erro de rede ao buscar aparelhos Midea na rede local (UDP).",
            ) from exc
        matched = next((d.ip for d in discovered if d.id == device_id and d.ip), None)
        if not matched:
            logger.warning("Aparelho Midea (id=%s) não encontrado na rede local (UDP).", device_id)
            raise HTTPException(
                status_code=504,
                detail="Ar-condicionado Midea não encontrado na rede local (UDP).",
            )
        return matched

    async def _recover_dhcp_ip(self) -> None:
        _, current_session = self._require_device()
        new_ip = await self._discover_ip(current_session.device_id)
        updated_session = current_session.model_copy(update={"ip": new_ip})
        self.session_manager.save(updated_session)
        await self.restore(updated_session)

    async def _run_with_dhcp_recovery(self, operation: Callable[[MideaAC], Awaitable[T]]) -> T:
        device, _ = self._require_device()
        try:
            return await operation(device)
        except Exception as exc:
            logger.warning("Operação falhou (%s) — tentando recuperação via DHCP", exc)
            await self._recover_dhcp_ip()
            refreshed_device, _ = self._require_device()
            return await operation(refreshed_device)

    async def _get_cloud_client(self, email: str, password: str):
        errors: list[str] = []
        for cloud_cls in [SmartHomeCloud, NetHomePlusCloud]:
            try:
                logger.debug("Tentando login na nuvem %s", cloud_cls.__name__)
                cloud = cloud_cls(account=email, password=password)
                with measure_step(f"midea_cloud_login_{cloud_cls.__name__}"):
                    await cloud.login()
                logger.info("Autenticado com sucesso na nuvem %s", cloud_cls.__name__)
                return cloud
            except CloudError as exc:
                errors.append(f"{cloud_cls.__name__}: {exc}")
                continue
        logger.warning("Falha de autenticação na nuvem Midea: %s", " | ".join(errors))
        raise HTTPException(
            status_code=401,
            detail="Falha ao autenticar na nuvem Midea. Verifique seu e-mail e senha.",
        )

    async def _fetch_keys(self, cloud, device_id: int) -> tuple[str, str]:
        last_exc: CloudError | None = None
        for endian in ["little", "big"]:
            udpid = Security.udpid(device_id.to_bytes(6, endian)).hex()
            try:
                with measure_step(f"midea_cloud_keys_{endian}"):
                    token, key = await cloud.get_token(udpid, device_id)
                return token, key
            except CloudError as exc:
                last_exc = exc
                continue
        logger.warning(
            "Falha ao obter token/chave Midea na nuvem (device_id=%s): %s",
            device_id,
            last_exc,
        )
        raise HTTPException(
            status_code=404,
            detail="Não foi possível obter token/chave de criptografia para o aparelho Midea.",
        )

    async def login(self, email: str, password: str) -> MideaSession:
        logger.info("Iniciando login Midea")
        self._pending_fields.clear()
        try:
            with measure_step("midea_udp_discover"):
                discovered = await Discover.discover(auto_connect=False)
        except OSError as exc:
            logger.error("Erro na descoberta UDP Midea: %s", exc)
            raise HTTPException(
                status_code=502,
                detail="Erro de rede ao buscar aparelhos Midea na rede local (UDP).",
            ) from exc
        if not discovered:
            logger.warning("Nenhum ar-condicionado Midea encontrado na rede local (UDP).")
            raise HTTPException(
                status_code=504,
                detail="Nenhum ar-condicionado Midea encontrado na rede local (UDP).",
            )

        target = next(
            (d for d in discovered if getattr(d, "type", None) == MIDEA_AC_DEVICE_TYPE),
            discovered[0],
        )

        cloud = await self._get_cloud_client(email, password)
        token, key = await self._fetch_keys(cloud, target.id)

        session = MideaSession(
            device_id=int(target.id),
            device_name=getattr(target, "name", None) or "Midea Split",
            ip=target.ip,
            token=token.hex() if isinstance(token, bytes) else str(token),
            key=key.hex() if isinstance(key, bytes) else str(key),
        )
        await self.restore(session)
        logger.info("Login Midea OK — device=%s (ip=%s)", session.device_name, session.ip)
        return session

    async def restore(self, session: MideaSession) -> None:
        self.session = session
        dev = MideaAC(ip=session.ip, port=MIDEA_PORT, device_id=session.device_id)
        try:
            with measure_step("midea_lan_authenticate"):
                await dev.authenticate(session.token, session.key)
        except AuthenticationError as exc:
            logger.warning(
                "Falha na autenticação LAN Midea (device=%s, ip=%s): %s",
                session.device_name,
                session.ip,
                exc,
            )
            raise HTTPException(
                status_code=401,
                detail=f"Falha na autenticação local LAN com o ar-condicionado Midea: {exc}",
            ) from exc
        except OSError as exc:
            logger.error(
                "Erro de rede na autenticação LAN Midea (device=%s, ip=%s): %s",
                session.device_name,
                session.ip,
                exc,
            )
            raise HTTPException(
                status_code=502,
                detail=f"Erro de comunicação LAN com o ar-condicionado Midea: {exc}",
            ) from exc
        self.device = dev
        self._state_loaded = False

    async def get_status(self, force: bool = False) -> AcStatus:
        if force:
            self._pending_fields.clear()

        async def _refresh(dev: MideaAC) -> None:
            with measure_step("midea_lan_refresh"):
                await dev.refresh()

        await self._run_with_dhcp_recovery(_refresh)
        self._state_loaded = True
        device, session = self._require_device()
        raw_status = MideaMapper.to_status(device, session)
        return self._apply_pending_fields(raw_status)

    async def send_command(self, command: AcCommand) -> AcStatus:
        async def _apply_and_send(dev: MideaAC) -> None:
            if not self._state_loaded:
                with measure_step("midea_lan_prerefresh"):
                    await dev.refresh()
                self._state_loaded = True
            MideaMapper.apply_command(dev, command)
            with measure_step("midea_lan_apply"):
                await dev.apply()

        await self._run_with_dhcp_recovery(_apply_and_send)
        device, session = self._require_device()
        raw_status = MideaMapper.to_status(device, session)
        updates = self._extract_command_updates(raw_status, command)
        if updates:
            self._register_pending_updates(updates)
            return raw_status.model_copy(update=updates)
        return raw_status