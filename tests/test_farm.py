from fagus.farm import SmartFarm


def test_read_all_zones():
    data = SmartFarm(seed=1).read_sensors()
    assert [z["zone"] for z in data["zones"]] == ["A동", "B동", "C동"]


def test_zone_name_is_flexible():
    farm = SmartFarm(seed=1)
    assert farm.read_sensors("a")["zones"][0]["zone"] == "A동"
    assert "error" in farm.read_sensors("Z동")


def test_alerts_flag_out_of_range():
    alerts = SmartFarm(seed=1).get_alerts()["alerts"]
    # A동 토마토는 기온 29.5°C(적정 18~27), 습도 86%(적정 60~80)로 시작한다
    a = {(x["zone"], x["sensor"]) for x in alerts}
    assert ("A동", "기온") in a and ("A동", "습도") in a


def test_control_device_changes_state_and_sensors():
    farm = SmartFarm(seed=1)
    before = farm.zones["B동"].sensors["soil_moisture"]
    result = farm.control_device("B동", "irrigation", True)
    assert result["current"] == "ON" and result["result"] == "변경 완료"
    farm.read_sensors()
    assert farm.zones["B동"].sensors["soil_moisture"] > before
    assert "error" in farm.control_device("B동", "rocket", True)


def test_crop_guide():
    farm = SmartFarm()
    assert farm.crop_guide("딸기")["optimal_ranges"]["기온"] == {"min": 15, "max": 25, "unit": "°C"}
    assert "error" in farm.crop_guide("바나나")
