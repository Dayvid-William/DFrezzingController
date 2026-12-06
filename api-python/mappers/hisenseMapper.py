from collections.abc import Callable
from enums import (
    Brand,
    FanSpeed,
    HisenseEco,
    HisenseFanSpeed,
    HisensePower,
    HisenseProperty,
    HisenseSleep,
    HisenseTempType,
    HisenseWorkMode,
    TempUnit,
    WorkMode,
)
from schemas import AcCommand, AcStatus

_HISENSE_TO_DOMAIN_MODE: dict[HisenseWorkMode, WorkMode] = {
    HisenseWorkMode.FAN: WorkMode.FAN,
    HisenseWorkMode.HEAT: WorkMode.HEAT,
    HisenseWorkMode.COOL: WorkMode.COOL,
    HisenseWorkMode.DRY: WorkMode.DRY,
    HisenseWorkMode.AUTO: WorkMode.AUTO,
}
_DOMAIN_TO_HISENSE_MODE: dict[WorkMode, HisenseWorkMode] = {
    domain: vendor for vendor, domain in _HISENSE_TO_DOMAIN_MODE.items()
}

_HISENSE_TO_DOMAIN_FAN: dict[HisenseFanSpeed, FanSpeed] = {
    HisenseFanSpeed.AUTO: FanSpeed.AUTO,
    HisenseFanSpeed.LOW: FanSpeed.LOW,
    HisenseFanSpeed.MEDIUM: FanSpeed.MEDIUM,
    HisenseFanSpeed.HIGH: FanSpeed.HIGH,
}
_DOMAIN_TO_HISENSE_FAN: dict[FanSpeed, HisenseFanSpeed] = {
    domain: vendor for vendor, domain in _HISENSE_TO_DOMAIN_FAN.items()
}

_HISENSE_TO_DOMAIN_TEMP_UNIT: dict[HisenseTempType, TempUnit] = {
    HisenseTempType.CELSIUS: TempUnit.CELSIUS,
    HisenseTempType.FAHRENHEIT: TempUnit.FAHRENHEIT,
}
_DOMAIN_TO_HISENSE_TEMP_UNIT: dict[TempUnit, HisenseTempType] = {
    domain: vendor for vendor, domain in _HISENSE_TO_DOMAIN_TEMP_UNIT.items()
}


def _celsius_to_fahrenheit(temp_c: int) -> int:
    return round((temp_c * 9) / 5 + 32)


def _fahrenheit_to_celsius(temp_f: int) -> int:
    return round(((temp_f - 32) * 5) / 9)


def _map_power(cmd: AcCommand) -> tuple[HisenseProperty, int]:
    vendor_power = HisensePower.ON if cmd.power else HisensePower.OFF
    return HisenseProperty.POWER, int(vendor_power)


def _map_temp(cmd: AcCommand, effective_unit: TempUnit = TempUnit.CELSIUS) -> tuple[HisenseProperty, int]:
    temp_c = cmd.targetTemp if cmd.targetTemp is not None else 22
    vendor_temp = _celsius_to_fahrenheit(temp_c) if effective_unit == TempUnit.FAHRENHEIT else temp_c
    return HisenseProperty.TARGET_TEMP, vendor_temp


def _map_mode(cmd: AcCommand) -> tuple[HisenseProperty, int]:
    vendor_mode = _DOMAIN_TO_HISENSE_MODE[cmd.mode or WorkMode.COOL]
    return HisenseProperty.WORK_MODE, int(vendor_mode)


def _map_fan(cmd: AcCommand) -> tuple[HisenseProperty, int]:
    vendor_fan = _DOMAIN_TO_HISENSE_FAN[cmd.fanSpeed or FanSpeed.AUTO]
    return HisenseProperty.FAN_SPEED, int(vendor_fan)


def _map_eco(cmd: AcCommand) -> tuple[HisenseProperty, int]:
    vendor_eco = HisenseEco.ENABLED if cmd.eco else HisenseEco.DISABLED
    return HisenseProperty.ECO, int(vendor_eco)


def _map_sleep(cmd: AcCommand) -> tuple[HisenseProperty, int]:
    vendor_sleep = HisenseSleep.ENABLED if cmd.sleep else HisenseSleep.DISABLED
    return HisenseProperty.SLEEP, int(vendor_sleep)


def _map_temp_unit(cmd: AcCommand) -> tuple[HisenseProperty, int]:
    vendor_unit = _DOMAIN_TO_HISENSE_TEMP_UNIT[cmd.tempUnit or TempUnit.CELSIUS]
    return HisenseProperty.TEMP_TYPE, int(vendor_unit)


_COMMAND_MAPPERS: dict[str, Callable[[AcCommand], tuple[HisenseProperty, int]]] = {
    "power": _map_power,
    "mode": _map_mode,
    "fanSpeed": _map_fan,
    "eco": _map_eco,
    "sleep": _map_sleep,
    "tempUnit": _map_temp_unit,
}


class HisenseMapper:
    @staticmethod
    def _parse_work_mode(raw: str | int | None) -> WorkMode:
        try:
            vendor_enum = HisenseWorkMode(int(raw if raw is not None else HisenseWorkMode.COOL))
            return _HISENSE_TO_DOMAIN_MODE[vendor_enum]
        except ValueError:
            return WorkMode.COOL

    @staticmethod
    def _parse_fan_speed(raw: str | int | None) -> FanSpeed:
        try:
            vendor_enum = HisenseFanSpeed(int(raw if raw is not None else HisenseFanSpeed.AUTO))
            return _HISENSE_TO_DOMAIN_FAN[vendor_enum]
        except ValueError:
            return FanSpeed.AUTO

    @staticmethod
    def _parse_flag(raw: str | int | None, enabled_value: int) -> bool | None:
        if raw is None:
            return None
        try:
            return int(raw) == enabled_value
        except ValueError:
            return None

    @staticmethod
    def parse_temp_unit(raw: object) -> TempUnit | None:
        if raw is None:
            return None
        try:
            vendor_enum = HisenseTempType(int(raw))
            return _HISENSE_TO_DOMAIN_TEMP_UNIT[vendor_enum]
        except (ValueError, TypeError):
            return None

    @classmethod
    def to_status(cls, device_name: str, raw_status: dict[str, str]) -> AcStatus:
        temp_unit = cls.parse_temp_unit(raw_status.get(HisenseProperty.TEMP_TYPE))

        raw_target_val = raw_status.get(HisenseProperty.TARGET_TEMP)
        if raw_target_val is None:
            target_temp = 22
        else:
            raw_target = int(raw_target_val)
            target_temp = (
                _fahrenheit_to_celsius(raw_target)
                if temp_unit == TempUnit.FAHRENHEIT
                else raw_target
            )

        raw_ambient = raw_status.get(HisenseProperty.AMBIENT_TEMP)
        if raw_ambient is None:
            ambient_temp = None
        else:
            ambient_int = int(raw_ambient)
            ambient_temp = (
                _fahrenheit_to_celsius(ambient_int)
                if temp_unit == TempUnit.FAHRENHEIT
                else ambient_int
            )

        return AcStatus(
            brand=Brand.HISENSE,
            deviceName=device_name,
            power=str(raw_status.get(HisenseProperty.POWER, "0")) == str(int(HisensePower.ON)),
            targetTemp=target_temp,
            ambientTemp=ambient_temp,
            mode=cls._parse_work_mode(raw_status.get(HisenseProperty.WORK_MODE)),
            fanSpeed=cls._parse_fan_speed(raw_status.get(HisenseProperty.FAN_SPEED)),
            swing=None,
            eco=cls._parse_flag(raw_status.get(HisenseProperty.ECO), int(HisenseEco.ENABLED)),
            sleep=cls._parse_flag(raw_status.get(HisenseProperty.SLEEP), int(HisenseSleep.ENABLED)),
            tempUnit=temp_unit,
        )

    @staticmethod
    def to_vendor_payload(
        command: AcCommand,
        current_unit: TempUnit = TempUnit.CELSIUS,
    ) -> dict[str, int]:
        effective_unit = command.tempUnit or current_unit
        payload: dict[str, int] = {}
        for field in command.model_dump(exclude_none=True):
            if field == "targetTemp":
                prop, encoded = _map_temp(command, effective_unit)
                payload[prop.value] = encoded
                continue
            mapper = _COMMAND_MAPPERS.get(field)
            if mapper:
                prop, encoded = mapper(command)
                payload[prop.value] = encoded
        return payload