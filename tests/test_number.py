import pytest
import logging
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.simple_pid_controller.number import (
    PID_NUMBER_ENTITIES,
    CONTROL_NUMBER_ENTITIES,
    PIDParameterNumber,
    ControlParameterNumber,
)
from custom_components.simple_pid_controller.const import (
    CONF_SETPOINT_ENTITY_ID,
    CONF_STEP_PREFIX,
    DEFAULT_INPUT_RANGE_MIN,
    DEFAULT_INPUT_RANGE_MAX,
    DEFAULT_OUTPUT_RANGE_MIN,
    DEFAULT_OUTPUT_RANGE_MAX,
    DEFAULT_STEPS,
    DOMAIN,
)


@pytest.mark.usefixtures("setup_integration")
async def test_number_platform(hass, config_entry):
    """Check that all Number entities from PID_NUMBER_ENTITIES are created."""

    numbers = hass.states.async_entity_ids("number")
    assert len(numbers) == len(PID_NUMBER_ENTITIES) + len(CONTROL_NUMBER_ENTITIES)


@pytest.mark.usefixtures("setup_integration")
@pytest.mark.parametrize("desc", PID_NUMBER_ENTITIES)
async def test_number_entity_attributes(hass, config_entry, desc):
    entity_id = f"number.{config_entry.entry_id}_{desc['key']}"
    state = hass.states.get(entity_id)

    attrs = state.attributes

    # Verify base attributes
    assert attrs["min"] == desc["min"]
    assert attrs["max"] == desc["max"]
    assert attrs["step"] == desc["step"]
    assert attrs.get("unit_of_measurement", "") == desc.get("unit", "")

    # Default value in the state
    assert state.state == str(desc.get("default", 0))

    ## Unique ID and name
    # assert state.object_id == f"{config_entry.entry_id}_{desc['key']}"
    # assert state.name == desc.get("name", state.name)


@pytest.mark.usefixtures("setup_integration")
@pytest.mark.parametrize(
    "key, icon",
    [
        ("kp", "mdi:alpha-p"),
        ("ki", "mdi:alpha-i"),
        ("kd", "mdi:alpha-d"),
        ("sample_time", "mdi:ray-vertex"),
    ],
)
async def test_pid_parameter_icons(hass, config_entry, key, icon):
    """PID parameters expose their intended icons."""
    state = hass.states.get(f"number.{config_entry.entry_id}_{key}")
    assert state.attributes["icon"] == icon


@pytest.mark.usefixtures("setup_integration")
@pytest.mark.parametrize(
    "last_value, expected",
    [
        (PID_NUMBER_ENTITIES[0]["min"] - 1, PID_NUMBER_ENTITIES[0]["min"]),
        (PID_NUMBER_ENTITIES[0]["max"] + 1, PID_NUMBER_ENTITIES[0]["max"]),
        (
            (PID_NUMBER_ENTITIES[0]["min"] + PID_NUMBER_ENTITIES[0]["max"]) / 2,
            (PID_NUMBER_ENTITIES[0]["min"] + PID_NUMBER_ENTITIES[0]["max"]) / 2,
        ),
    ],
)
async def test_async_added_to_hass_clamps_pid_value(
    hass, config_entry, monkeypatch, last_value, expected
):
    """Test that restored PIDParameterNumber clamps values outside range to min/max."""
    desc = PID_NUMBER_ENTITIES[0]
    num = PIDParameterNumber(hass, config_entry, desc)

    async def fake_get_last_number_data():
        return type("Last", (), {"native_value": last_value})

    monkeypatch.setattr(num, "async_get_last_number_data", fake_get_last_number_data)

    await num.async_added_to_hass()
    assert num.native_value == expected


@pytest.mark.usefixtures("setup_integration")
async def test_async_added_to_hass_clamps_control_value(
    hass, config_entry, monkeypatch
):
    """Test that restored ControlParameterNumber clamps values outside dynamic range to min/max."""
    for desc in CONTROL_NUMBER_ENTITIES:
        num = ControlParameterNumber(hass, config_entry, desc)
        min_val = num._attr_native_min_value
        max_val = num._attr_native_max_value

        # Below minimum should clamp to min_val
        async def fake_last_below():
            return type("Last", (), {"native_value": min_val - 1})

        monkeypatch.setattr(num, "async_get_last_number_data", fake_last_below)
        await num.async_added_to_hass()
        assert num.native_value == min_val

        # Above maximum should clamp to max_val
        async def fake_last_above():
            return type("Last", (), {"native_value": max_val + 1})

        monkeypatch.setattr(num, "async_get_last_number_data", fake_last_above)
        await num.async_added_to_hass()
        assert num.native_value == max_val

        # Value within range should be set as is
        mid = (min_val + max_val) / 2

        async def fake_last_within():
            return type("Last", (), {"native_value": mid})

        monkeypatch.setattr(num, "async_get_last_number_data", fake_last_within)
        await num.async_added_to_hass()
        assert num.native_value == mid


@pytest.mark.usefixtures("setup_integration")
@pytest.mark.parametrize(
    "clazz, desc, sample_value",
    [
        (PIDParameterNumber, PID_NUMBER_ENTITIES[0], PID_NUMBER_ENTITIES[0]["default"]),
        (
            ControlParameterNumber,
            CONTROL_NUMBER_ENTITIES[0],
            CONTROL_NUMBER_ENTITIES[0]["default"],
        ),
    ],
)
async def test_async_set_native_value_triggers_write(
    hass, config_entry, monkeypatch, clazz, desc, sample_value
):
    """Test that async_set_native_value sets value and calls async_write_ha_state."""
    num = clazz(hass, config_entry, desc)
    write_calls = []

    def fake_write_state():
        write_calls.append(True)

    monkeypatch.setattr(num, "async_write_ha_state", fake_write_state)

    await num.async_set_native_value(sample_value)
    assert num.native_value == sample_value
    assert write_calls, "async_write_ha_state was not called"


@pytest.mark.usefixtures("setup_integration")
@pytest.mark.parametrize(
    "invalid_key, expected_min, expected_max",
    [
        ("input_invalid", DEFAULT_INPUT_RANGE_MIN, DEFAULT_INPUT_RANGE_MAX),
        ("output_invalid", DEFAULT_OUTPUT_RANGE_MIN, DEFAULT_OUTPUT_RANGE_MAX),
    ],
)
async def test_controlparameter_number_unexpected_key(
    hass, config_entry, caplog, invalid_key, expected_min, expected_max
):
    """Test that ControlParameterNumber logs error and uses default range for unexpected key."""
    desc = {
        "name": "Invalid",
        "key": invalid_key,
        "unit": "",
        "step": 1.0,
        "default": 0.0,
        "entity_category": None,
    }
    caplog.set_level(logging.ERROR)
    num = ControlParameterNumber(hass, config_entry, desc)
    assert f"Unknown PID key '{invalid_key}'. Using default values:" in caplog.text
    assert num._attr_native_min_value == expected_min
    assert num._attr_native_max_value == expected_max


@pytest.mark.usefixtures("setup_integration")
@pytest.mark.parametrize("desc", PID_NUMBER_ENTITIES)
async def test_pid_number_step_from_options(hass, config_entry, desc):
    """Test that PIDParameterNumber reads step from CONF_STEP_PREFIX+key in options."""
    from types import SimpleNamespace
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    custom_step = 0.5
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id=f"step_test_{desc['key']}",
        data=config_entry.data,
        options={f"{CONF_STEP_PREFIX}{desc['key']}": custom_step},
    )
    entry.runtime_data = SimpleNamespace(handle=config_entry.runtime_data.handle)

    num = PIDParameterNumber(hass, entry, desc)
    assert num._attr_native_step == custom_step


@pytest.mark.usefixtures("setup_integration")
@pytest.mark.parametrize("desc", PID_NUMBER_ENTITIES)
async def test_pid_number_step_defaults(hass, config_entry, desc):
    """Test that PIDParameterNumber falls back to DEFAULT_STEPS when no option is set."""
    num = PIDParameterNumber(hass, config_entry, desc)
    assert num._attr_native_step == DEFAULT_STEPS[desc["key"]]


@pytest.mark.usefixtures("setup_integration")
@pytest.mark.parametrize("desc", CONTROL_NUMBER_ENTITIES)
async def test_control_number_step_from_options(hass, config_entry, desc):
    """Test that ControlParameterNumber reads step from CONF_STEP_PREFIX+key in options."""
    from types import SimpleNamespace
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    custom_step = 2.0
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id=f"step_test_{desc['key']}",
        data=config_entry.data,
        options={f"{CONF_STEP_PREFIX}{desc['key']}": custom_step},
    )
    entry.runtime_data = SimpleNamespace(handle=config_entry.runtime_data.handle)

    num = ControlParameterNumber(hass, entry, desc)
    assert num._attr_native_step == custom_step


@pytest.mark.usefixtures("setup_integration")
@pytest.mark.parametrize("desc", CONTROL_NUMBER_ENTITIES)
async def test_control_number_step_defaults(hass, config_entry, desc):
    """Test that ControlParameterNumber falls back to DEFAULT_STEPS when no option is set."""
    num = ControlParameterNumber(hass, config_entry, desc)
    assert num._attr_native_step == DEFAULT_STEPS[desc["key"]]


@pytest.mark.usefixtures("setup_integration")
async def test_manual_setpoint_unavailable_with_sensor(hass, config_entry, monkeypatch):
    """Only the manual setpoint becomes unavailable when a sensor is configured."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        entry_id="sensor_setpoint_test",
        data=config_entry.data,
        options={CONF_SETPOINT_ENTITY_ID: "sensor.target"},
    )
    entry.runtime_data = config_entry.runtime_data
    setpoint = ControlParameterNumber(hass, entry, CONTROL_NUMBER_ENTITIES[0])
    output_min = ControlParameterNumber(hass, entry, CONTROL_NUMBER_ENTITIES[1])

    assert not setpoint.available
    assert output_min.available

    async def last_value():
        return type("Last", (), {"native_value": 23.0})

    monkeypatch.setattr(setpoint, "async_get_last_number_data", last_value)
    await setpoint.async_added_to_hass()
    assert setpoint.native_value == 23.0
    with pytest.raises(HomeAssistantError, match="manual setpoint is inactive"):
        await setpoint.async_set_native_value(24.0)
    assert setpoint.native_value == 23.0


@pytest.mark.usefixtures("setup_integration")
async def test_manual_setpoint_available_without_sensor(hass, config_entry):
    """Keep the manual setpoint available when no sensor is configured."""
    setpoint = ControlParameterNumber(hass, config_entry, CONTROL_NUMBER_ENTITIES[0])
    assert setpoint.available


@pytest.mark.usefixtures("setup_integration")
async def test_setpoint_restored_after_sensor_removed(hass, config_entry):
    """Keep the manual value across options reloads while disabling its control."""
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "number", DOMAIN, f"{config_entry.entry_id}_setpoint"
    )
    assert entity_id is not None
    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id, "value": 23}, blocking=True
    )
    hass.states.async_set("sensor.target", "30")
    hass.config_entries.async_update_entry(
        config_entry, options={CONF_SETPOINT_ENTITY_ID: "sensor.target"}
    )
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "unavailable"

    hass.config_entries.async_update_entry(config_entry, options={})
    await hass.async_block_till_done()
    assert float(hass.states.get(entity_id).state) == 23
