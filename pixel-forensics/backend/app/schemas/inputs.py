from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Scan(Strict):
    sigma: float = Field(1.2, ge=0.3, le=5)
    kernel: Literal[3, 5, 7, 9, 11, 15, 21] = 7
    verify_google: bool = False
    auto_restore: bool = False


Percent = Annotated[int, Field(ge=0, le=100)]
Adjustment = Annotated[int, Field(ge=-50, le=50)]


class Edit(Strict):
    mode: Literal["Conservative", "Balanced", "Strong", "Custom"] = "Conservative"
    filter: Literal["Bilateral", "Gaussian", "Median", "Non-local means", "Wavelet", "Neural"] = (
        "Bilateral"
    )
    noise: Percent = 18
    detail: Percent = 75
    color: Percent = 95
    deblock: Percent = 12
    texture: Percent = 5
    edge: Percent = 8
    brightness: Adjustment = 0
    contrast: Adjustment = 0
    warmth: Adjustment = 0
    local: Percent = 0
    highlights: Adjustment = 0
    shadows: Adjustment = 0
    inpaint: bool = False

    @model_validator(mode="before")
    @classmethod
    def preset(cls, data):
        if not isinstance(data, dict):
            return data
        if data.get("mode") == "Strong":
            return {
                "noise": 62,
                "detail": 50,
                "color": 85,
                "deblock": 54,
                "texture": 24,
                "edge": 27,
                **data,
            }
        if data.get("mode") == "Balanced":
            return {
                "noise": 36,
                "detail": 65,
                "color": 90,
                "deblock": 30,
                "texture": 18,
                "edge": 17,
                **data,
            }
        return data
