from pydantic import AliasChoices, BaseModel, Field
from enums import Brand, FanSpeed, SwingMode, TempUnit, WorkMode


class LoginRequest(BaseModel):
    brand: Brand
    email: str
    password: str


class AcCapabilities(BaseModel):
    modes: list[WorkMode] = Field(
        default_factory=lambda: [
            WorkMode.COOL,
            WorkMode.DRY,
            WorkMode.FAN,
            WorkMode.AUTO,
        ]
    )
    fanSpeeds: list[FanSpeed] = Field(
        default_factory=lambda: [
            FanSpeed.AUTO,
            FanSpeed.LOW,
            FanSpeed.MEDIUM,
            FanSpeed.HIGH,
        ]
    )
    swing: bool = False
    eco: bool = True
    sleep: bool = True


class AcStatus(BaseModel):
    brand: Brand
    deviceName: str
    power: bool
    targetTemp: int
    ambientTemp: int | None = None
    mode: WorkMode
    fanSpeed: FanSpeed
    swing: SwingMode | None = None
    eco: bool | None = None
    sleep: bool | None = None
    tempUnit: TempUnit | None = None
    capabilities: AcCapabilities = Field(default_factory=AcCapabilities)


class AcCommand(BaseModel):
    power: bool | None = None
    targetTemp: int | None = Field(
        default=None,
        ge=16,
        le=30,
        validation_alias=AliasChoices("targetTemp", "target_temp"),
    )
    mode: WorkMode | None = None
    fanSpeed: FanSpeed | None = Field(
        default=None,
        validation_alias=AliasChoices("fanSpeed", "fan_speed"),
    )
    swing: SwingMode | None = None
    eco: bool | None = None
    sleep: bool | None = None
    tempUnit: TempUnit | None = Field(
        default=None,
        validation_alias=AliasChoices("tempUnit", "temp_unit"),
    )