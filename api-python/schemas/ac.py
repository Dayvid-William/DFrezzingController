from pydantic import AliasChoices, BaseModel, Field
from enums import Brand, FanSpeed, SwingMode, TempUnit, WorkMode


class LoginRequest(BaseModel):
    brand: Brand
    email: str
    password: str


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