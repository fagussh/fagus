"""스마트팜 시뮬레이터: 구역별 센서, 제어 장치, 작물 재배 가이드.

실제 센서/PLC 대신 시뮬레이션 값을 사용한다. 실제 농장에 연결할 때는
`SmartFarm`과 같은 메서드를 가진 클래스를 만들어 교체하면 된다.
"""

from __future__ import annotations

import random
import threading
from dataclasses import dataclass, field
from datetime import datetime

# 작물별 적정 환경 범위 (일반적인 시설재배 기준값, 품종/생육단계에 따라 다름)
CROP_GUIDES: dict[str, dict] = {
    "토마토": {
        "temperature": (18, 27), "humidity": (60, 80), "soil_moisture": (60, 80),
        "co2": (400, 1000), "ph": (5.8, 6.8), "ec": (2.0, 3.5),
        "tips": [
            "주간 22~27°C, 야간 15~18°C로 주야간 온도차를 유지하면 착과에 유리합니다.",
            "습도가 85%를 넘으면 잿빛곰팡이병 위험이 커지니 환기를 늘리세요.",
            "곁순은 주 1회 제거하고, 화방 아래 잎은 순차적으로 따 줍니다.",
        ],
    },
    "딸기": {
        "temperature": (15, 25), "humidity": (60, 75), "soil_moisture": (55, 75),
        "co2": (400, 1000), "ph": (5.5, 6.5), "ec": (0.8, 1.5),
        "tips": [
            "개화기 주간 20~25°C, 야간 5~8°C가 적정합니다.",
            "꿀벌 활동을 위해 개화기에는 하우스 내 온도를 18°C 이상으로 유지하세요.",
            "EC가 높으면 팁번(잎끝 마름)이 생기기 쉬우니 1.5 이하로 관리하세요.",
        ],
    },
    "상추": {
        "temperature": (15, 22), "humidity": (60, 80), "soil_moisture": (60, 80),
        "co2": (400, 1000), "ph": (6.0, 7.0), "ec": (1.0, 2.0),
        "tips": [
            "25°C 이상 고온이 지속되면 추대(꽃대)가 생기기 쉽습니다.",
            "수경재배라면 양액 온도를 18~22°C로 유지하세요.",
        ],
    },
    "파프리카": {
        "temperature": (20, 27), "humidity": (65, 80), "soil_moisture": (60, 80),
        "co2": (400, 1000), "ph": (5.8, 6.5), "ec": (2.0, 3.0),
        "tips": [
            "야간 온도가 16°C 아래로 떨어지면 기형과가 늘어납니다.",
            "광이 강한 여름에는 차광막(30~40%)을 활용하세요.",
        ],
    },
    "오이": {
        "temperature": (20, 28), "humidity": (70, 85), "soil_moisture": (65, 85),
        "co2": (400, 1000), "ph": (5.5, 6.5), "ec": (1.8, 2.5),
        "tips": [
            "오이는 수분 요구량이 많아 맑은 날 오후 관수량을 늘려야 합니다.",
            "노균병 예방을 위해 아침 결로 시간을 줄이도록 환기하세요.",
        ],
    },
}

SENSOR_LABELS = {
    "temperature": ("기온", "°C"),
    "humidity": ("습도", "%"),
    "soil_moisture": ("토양수분", "%"),
    "co2": ("CO2", "ppm"),
    "light": ("광량", "lux"),
    "ph": ("pH", ""),
    "ec": ("EC", "dS/m"),
}

DEVICES = {
    "irrigation": "관수 펌프",
    "vent": "천창 환기",
    "fan": "유동팬",
    "heater": "난방기",
    "led": "보광등",
    "shade": "차광막",
}


@dataclass
class Zone:
    name: str
    crop: str
    sensors: dict[str, float]
    devices: dict[str, bool] = field(default_factory=lambda: {d: False for d in DEVICES})


class SmartFarm:
    """구역 3개짜리 시뮬레이션 농장. 장치 상태에 따라 센서 값이 조금씩 변한다."""

    def __init__(self, seed: int | None = None):
        self._rng = random.Random(seed)
        self._lock = threading.Lock()
        self.zones: dict[str, Zone] = {
            "A동": Zone("A동", "토마토", {
                "temperature": 29.5, "humidity": 86.0, "soil_moisture": 58.0,
                "co2": 620, "light": 42000, "ph": 6.2, "ec": 2.6}),
            "B동": Zone("B동", "딸기", {
                "temperature": 21.0, "humidity": 68.0, "soil_moisture": 48.0,
                "co2": 510, "light": 35000, "ph": 6.0, "ec": 1.9}),
            "C동": Zone("C동", "상추", {
                "temperature": 19.5, "humidity": 72.0, "soil_moisture": 70.0,
                "co2": 450, "light": 28000, "ph": 6.5, "ec": 1.4}),
        }

    # ---- 조회 ----
    def resolve_zone(self, zone: str) -> Zone | None:
        key = zone.strip().upper().replace("동", "") + "동"
        return self.zones.get(key)

    def read_sensors(self, zone: str | None = None) -> dict:
        with self._lock:
            self._tick()
            targets = [self.resolve_zone(zone)] if zone else list(self.zones.values())
            if targets == [None]:
                return {"error": f"'{zone}' 구역이 없습니다. 가능한 구역: {', '.join(self.zones)}"}
            return {
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "zones": [self._zone_snapshot(z) for z in targets],
            }

    def get_alerts(self) -> dict:
        with self._lock:
            alerts = []
            for z in self.zones.values():
                guide = CROP_GUIDES.get(z.crop, {})
                for key, value in z.sensors.items():
                    if key not in guide:
                        continue
                    low, high = guide[key]
                    label, unit = SENSOR_LABELS[key]
                    if value < low:
                        alerts.append({"zone": z.name, "crop": z.crop, "sensor": label,
                                       "value": value, "unit": unit, "status": "낮음",
                                       "range": [low, high]})
                    elif value > high:
                        alerts.append({"zone": z.name, "crop": z.crop, "sensor": label,
                                       "value": value, "unit": unit, "status": "높음",
                                       "range": [low, high]})
            return {"count": len(alerts), "alerts": alerts}

    @staticmethod
    def crop_guide(crop: str) -> dict:
        crop = crop.strip()
        guide = CROP_GUIDES.get(crop)
        if guide is None:
            return {"error": f"'{crop}' 가이드가 없습니다. 지원 작물: {', '.join(CROP_GUIDES)}"}
        ranges = {
            SENSOR_LABELS[k][0]: {"min": v[0], "max": v[1], "unit": SENSOR_LABELS[k][1]}
            for k, v in guide.items() if k != "tips"
        }
        return {"crop": crop, "optimal_ranges": ranges, "tips": guide["tips"]}

    # ---- 제어 ----
    def control_device(self, zone: str, device: str, on: bool) -> dict:
        with self._lock:
            z = self.resolve_zone(zone)
            if z is None:
                return {"error": f"'{zone}' 구역이 없습니다. 가능한 구역: {', '.join(self.zones)}"}
            if device not in DEVICES:
                return {"error": f"'{device}' 장치가 없습니다. 가능한 장치: {', '.join(DEVICES)}"}
            before = z.devices[device]
            z.devices[device] = on
            return {
                "zone": z.name, "device": DEVICES[device],
                "previous": "ON" if before else "OFF", "current": "ON" if on else "OFF",
                "result": "변경 없음" if before == on else "변경 완료",
            }

    # ---- 내부 ----
    def _zone_snapshot(self, z: Zone) -> dict:
        readings = {}
        for key, value in z.sensors.items():
            label, unit = SENSOR_LABELS[key]
            readings[label] = f"{value:g}{unit}"
        devices = {DEVICES[d]: ("ON" if s else "OFF") for d, s in z.devices.items()}
        return {"zone": z.name, "crop": z.crop, "sensors": readings, "devices": devices}

    def _tick(self) -> None:
        """조회할 때마다 장치 상태를 반영해 센서 값을 조금씩 갱신한다."""
        for z in self.zones.values():
            s, d, r = z.sensors, z.devices, self._rng
            s["temperature"] += (-0.8 if d["vent"] else 0) + (0.8 if d["heater"] else 0) \
                + (-0.3 if d["shade"] else 0) + r.uniform(-0.2, 0.2)
            s["humidity"] += (-2.5 if d["vent"] else 0) + (-0.8 if d["fan"] else 0) \
                + (1.0 if d["irrigation"] else 0) + r.uniform(-0.5, 0.5)
            s["soil_moisture"] += (3.0 if d["irrigation"] else -0.4) + r.uniform(-0.2, 0.2)
            s["co2"] += (-30 if d["vent"] else 5) + r.uniform(-5, 5)
            s["light"] += (-8000 if d["shade"] else 0) + (5000 if d["led"] else 0)
            # 물리적 범위로 제한하고 보기 좋게 반올림
            s["temperature"] = round(min(max(s["temperature"], -5), 45), 1)
            s["humidity"] = round(min(max(s["humidity"], 10), 100), 1)
            s["soil_moisture"] = round(min(max(s["soil_moisture"], 0), 100), 1)
            s["co2"] = round(min(max(s["co2"], 300), 3000))
            s["light"] = round(min(max(s["light"], 0), 100000))
