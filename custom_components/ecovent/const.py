"""Constants for the Blauberg Vento integration."""

DOMAIN = "ecovent"

DEFAULT_NAME = "ecofanv2"
DEFAULT_PORT = 4000
DEFAULT_PASSWORD = "1111"
DEFAULT_SCAN_INTERVAL = 30

SERVICE_SET_AIRFLOW = "set_airflow"
SERVICE_CLEAR_FILTER_REMINDER = "clear_filter_reminder"
SERVICE_HUMIDITY_SENSOR_TURN_ON = "humidity_sensor_turn_on"
SERVICE_HUMIDITY_SENSOR_TURN_OFF = "humidity_sensor_turn_off"
# The misspelling is kept: it is the public name of an existing action.
SERVICE_SET_HUMIDITY_THRESHOLD = "set_humidity_sensor_treshold_percentage"
