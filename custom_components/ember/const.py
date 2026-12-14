"""Constants for Ember."""

from typing import Final

DOMAIN: Final = "ember"

SUBENTRY_THERMOSTAT: Final = "thermostat"
SUBENTRY_CENTRAL_HEATING: Final = "central_heating"

# Holds the heating demand entities. Created with the entry, and by migration
# for entries from before it existed.
CENTRAL_HEATING_SUBENTRY: Final = {
    "data": {},
    "subentry_type": SUBENTRY_CENTRAL_HEATING,
    "title": "Central heating",
    "unique_id": SUBENTRY_CENTRAL_HEATING,
}

CONF_THERMOSTATS: Final = "thermostats"

PRESET_FROST: Final = "frost"
PRESET_ECO: Final = "eco"
PRESET_COMFORT: Final = "comfort"
PRESET_BOOST: Final = "boost"
PRESETS: Final = (PRESET_FROST, PRESET_ECO, PRESET_COMFORT, PRESET_BOOST)
# What a new thermostat starts on.
DEFAULT_PRESET: Final = PRESET_ECO
AWAY_SUFFIX: Final = "_away"

SECTION_PRESENCE: Final = "presence"
CONF_ENTITY: Final = "entity"

SECTION_PRESETS: Final = "presets"

SECTION_CONTROL: Final = "control"
CONF_KP: Final = "kp"
CONF_KI: Final = "ki"
CONF_KD: Final = "kd"
CONF_INTERVAL: Final = "interval"
CONF_CYCLE: Final = "cycle"
CONF_MIN_SWITCH_TIME: Final = "min_switch_time"

SECTION_SUPPLY: Final = "supply"
CONF_REFERENCE: Final = "reference"

SECTION_SAFETY: Final = "safety"
CONF_SENSOR_TIMEOUT: Final = "sensor_timeout"
CONF_FALLBACK_OUTPUT: Final = "fallback_output"

SECTION_WINDOW: Final = "window"
CONF_OPEN_DELAY: Final = "open_delay"
CONF_CLOSE_DELAY: Final = "close_delay"

SECTION_MANUAL: Final = "manual_control"
CONF_TIMEOUT: Final = "timeout"

CONF_AREA: Final = "area"
CONF_SENSOR: Final = "temperature_sensor"
CONF_HEATERS: Final = "heaters"
CONF_OPENING: Final = "opening_degree"
CONF_CLOSING: Final = "closing_degree"
CONF_WINDOW: Final = "window_sensor"
# A thermostat's own presence entity, used instead of the central one.
CONF_PRESENCE: Final = "presence_entity"
CONF_CALIBRATION: Final = "temperature_calibration"
CONF_EXTERNAL_INPUT: Final = "external_temperature_input"
CONF_CENTRAL_HEATING: Final = "central_heating"
CONF_USE_CENTRAL_PRESETS: Final = "use_central_presets"
CONF_USE_CENTRAL_CONTROL: Final = "use_central_control"

DEFAULT_PRESETS: Final = {
    PRESET_FROST: 7.0,
    f"{PRESET_FROST}{AWAY_SUFFIX}": 7.0,
    PRESET_ECO: 17.0,
    f"{PRESET_ECO}{AWAY_SUFFIX}": 15.0,
    PRESET_COMFORT: 20.0,
    f"{PRESET_COMFORT}{AWAY_SUFFIX}": 17.0,
    PRESET_BOOST: 23.0,
    f"{PRESET_BOOST}{AWAY_SUFFIX}": 19.0,
}

# Gains in % output per kelvin, starting from Better Thermostat's PID defaults.
DEFAULT_CONTROL: Final = {
    CONF_KP: 60.0,
    CONF_KI: 0.01,
    CONF_KD: 2000.0,
    CONF_INTERVAL: 300,
    CONF_CYCLE: 10,
    CONF_MIN_SWITCH_TIME: 30,
}

# The Ember entry's options: settings every thermostat shares.
DEFAULT_CENTRAL: Final = {
    SECTION_PRESENCE: {},
    SECTION_PRESETS: DEFAULT_PRESETS,
    SECTION_CONTROL: DEFAULT_CONTROL,
    SECTION_SUPPLY: {CONF_REFERENCE: 55},
    SECTION_SAFETY: {CONF_SENSOR_TIMEOUT: 120, CONF_FALLBACK_OUTPUT: 20},
    SECTION_WINDOW: {CONF_OPEN_DELAY: 30, CONF_CLOSE_DELAY: 0},
    SECTION_MANUAL: {CONF_TIMEOUT: 60},
}

MIN_TEMP: Final = 5.0
MAX_TEMP: Final = 30.0
TEMP_STEP: Final = 0.5

SERVICE_RESUME: Final = "resume"
SERVICE_SET_PRESET_MODE_FOR: Final = "set_preset_mode_for"
ATTR_DURATION: Final = "duration"

# Smallest valve change worth a write. Battery TRVs pay for every radio message,
# and a few percent makes no difference to the room.
VALVE_DEADBAND: Final = 5
# Seconds a smaller change must keep pointing the same way before it is written
# anyway. Without it the integral can't fine-tune a steady opening, which leaves
# the room cycling; this caps those writes at three pairs an hour.
VALVE_SUSTAIN: Final = 20 * 60
# Above this opening, in percent, a valve counts as calling for heat.
DEMAND_THRESHOLD: Final = 5
# Seconds after our own write in which reports from that device are not manual.
# Zigbee TRVs report several in-between states, and the TRVZB adjusts its own
# setpoint shortly after being written to (VTherm ignores 15 s for this).
SETTLE_WINDOW: Final = 30
# Differences smaller than these between what we sent and what a device reports
# are rounding, not someone changing it.
TEMP_TOLERANCE: Final = 0.25
NUMBER_TOLERANCE: Final = 1
# Longest gap the PID integrates over. After a long gap, such as HA being down,
# integrating the whole gap would wind the output up on stale information.
PID_MAX_DT: Final = 900
# Kelvin from the target within which the integral always adjusts. Further
# away it pauses while the room moves towards the target. In the Office the
# integral climbed from about 15 to 50 % during each morning warm-up, which
# overshot the room by up to 1 K and then left it below target.
INTEGRAL_BAND: Final = 0.5
# Smallest supply minus room temperature, in kelvin, that output is scaled by.
# Closer than this the water barely heats, such as with the fire out, so the
# output goes to 100 % and the integral holds instead of dividing by nearly 0.
SUPPLY_MIN_DELTA: Final = 5
# Kelvin the supply must move since the last control step to act before the
# next one. When the fire is stoked, a wide-open valve can lift the room within
# ten minutes; smaller wobbles while it burns wait for the regular interval.
SUPPLY_JUMP: Final = 5
# Smallest change, in kelvin, worth writing to a device's calibration or external
# temperature input. Battery TRVs pay for every write, and devices regulate to
# about half a degree anyway.
ROOM_TEMPERATURE_DEADBAND: Final = 0.3
# Seconds to wait for a device to report its temperature after its calibration
# was written. Until it does, its reading still has the old offset, and
# correcting again would count the same difference twice. Some devices only
# report on change, so the wait has a limit.
CALIBRATION_SETTLE: Final = 30 * 60
# Seconds after which the room temperature is written to an external input
# again even if unchanged. Some devices drop an external reading that isn't
# refreshed and go back to their own sensor.
EXTERNAL_INPUT_REFRESH: Final = 30 * 60
# Longest HA shutdown waits for the hand-back writes to go out.
HAND_BACK_TIMEOUT: Final = 10
