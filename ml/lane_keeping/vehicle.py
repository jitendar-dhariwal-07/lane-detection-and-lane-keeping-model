"""Vehicle reference configuration for image-space lane analysis."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class VehicleProfile:
    drive_side: str = "LHD"
    reference_x_ratio: float = .5
    reference_y_ratio: float = .75
    vehicle_width_m: float | None = None
    camera_lateral_offset_m: float | None = None
    camera_vertical_offset_m: float | None = None
    camera_pitch_deg: float | None = None

    def __post_init__(self):
        if self.drive_side not in {"RHD", "LHD"}:
            raise ValueError("drive_side must be RHD or LHD")
        if not 0 < self.reference_x_ratio < 1 or not 0 < self.reference_y_ratio < 1:
            raise ValueError("image reference ratios must be between 0 and 1")
        for value in (self.vehicle_width_m, self.camera_lateral_offset_m,
                      self.camera_vertical_offset_m, self.camera_pitch_deg):
            if value is not None and not math.isfinite(value):
                raise ValueError("camera and vehicle parameters must be finite")
        if self.vehicle_width_m is not None and self.vehicle_width_m <= 0:
            raise ValueError("vehicle width must be positive")

    @property
    def reference_method(self):
        return "approximate_image_reference" if self.reference_x_ratio == .5 else "configured_image_reference"
