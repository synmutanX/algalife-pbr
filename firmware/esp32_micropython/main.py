"""UNTESTED ON HARDWARE: MicroPython firmware stub for the AlgaLife PBR logger.

Target: ESP32 running MicroPython. Once per ``READ_INTERVAL_S`` it reads the
four sensors, builds one JSON record per reading in the AlgaLife long/tidy
data format, and POSTs each record to the API's ``/readings`` endpoint.

Nothing in this file has been run on a real board. The pins, ADC scaling, pH
calibration, and SCD4x command sequence are examples to be verified. Hardware
libraries (``machine``, ``network``, ``urequests``, ``onewire``, ``ds18x20``)
are imported inside functions only, so importing this module on a normal
computer touches no device. ``main()`` runs only under the ``__main__`` guard.
"""

import time

# CHANGE_ME: fill in your own values before flashing. No real secrets here.
WIFI_SSID = "CHANGE_ME"
WIFI_PASSWORD = "CHANGE_ME"
API_URL = "http://CHANGE_ME:8000/readings"  # LAN address of the AlgaLife API
DEVICE_ID = "esp32-CHANGE_ME"  # unique id for this reactor/device
FIRMWARE_VERSION = "0.1.0-untested"
CALIBRATION_ID = None  # set to a stored calibration id once one exists

READ_INTERVAL_S = 60

# Example ESP32 pins and bus settings: verify against hardware/wiring.md and
# your board. ADC1 pins (32-39) are used because ADC2 conflicts with WiFi.
LED_PIN = 25
PHOTODIODE_ADC_PIN = 34
DS18B20_PIN = 4
PH_ADC_PIN = 35
I2C_SDA_PIN = 21
I2C_SCL_PIN = 22
SCD4X_I2C_ADDRESS = 0x62
ADC_SAMPLES = 16

# Analog pH input: PH-4502C output -> 33 kOhm -> GPIO35 -> 27 kOhm -> GND.
# Ratio 0.45: a 5.0 V board output becomes 2.25 V at the pin, below the 3.0 V
# design limit and below the ADC range top where the converter is non-linear.
PH_DIVIDER_R_SERIES_OHM = 33000
PH_DIVIDER_R_GROUND_OHM = 27000
PH_DIVIDER_RATIO = PH_DIVIDER_R_GROUND_OHM / (PH_DIVIDER_R_SERIES_OHM + PH_DIVIDER_R_GROUND_OHM)
ADC_VREF_V = 3.3
ADC_MAX_COUNTS = 4095

# Two-point calibration inputs, NOT defaults. Calibrate against the PH-4502C
# output voltage: pH = slope * board_volts + offset. Both are deliberately
# unset; measure two pH buffers and fit the line before expecting a pH value.
PH_SLOPE_PH_PER_VOLT = None
PH_OFFSET_PH = None

# SCD4x commands from the Sensirion interface description.
SCD4X_STOP_PERIODIC_MEASUREMENT = 0x3F86
SCD4X_START_PERIODIC_MEASUREMENT = 0x21B1
SCD4X_READ_MEASUREMENT = 0xEC05


def timestamp_utc():
    """Return the current UTC time as an ISO 8601 string, e.g. 2026-12-07T12:34:56Z."""
    now = time.gmtime()
    return f"{now[0]:04d}-{now[1]:02d}-{now[2]:02d}T{now[3]:02d}:{now[4]:02d}:{now[5]:02d}Z"


def make_record(quantity, value, unit):
    """Build one reading record in the AlgaLife data format."""
    return {
        "timestamp": timestamp_utc(),
        "device_id": DEVICE_ID,
        "quantity": quantity,
        "value": float(value),
        "unit": unit,
        "source": "measured",
        "calibration_id": CALIBRATION_ID,
        "firmware_version": FIRMWARE_VERSION,
    }


def connect_wifi(timeout_s=30):
    """Join the configured WiFi network and wait until it is connected."""
    import network

    station = network.WLAN(network.STA_IF)
    station.active(True)
    if not station.isconnected():
        station.connect(WIFI_SSID, WIFI_PASSWORD)
    started = time.time()
    while not station.isconnected():
        if time.time() - started > timeout_s:
            raise OSError("WiFi did not connect; check WIFI_SSID and WIFI_PASSWORD")
        time.sleep(1)
    print("wifi connected:", station.ifconfig()[0])


def sync_clock():
    """Set the device clock over NTP so timestamps are real UTC, not 1970."""
    import ntptime

    ntptime.settime()
    print("clock set:", timestamp_utc())


def post_reading(record):
    """POST one JSON record to the API. Called from main() only."""
    import urequests

    response = urequests.post(API_URL, json=record)
    try:
        print("POST", API_URL, "->", response.status_code)
    finally:
        response.close()


def read_ds18b20_temperature():
    """Read the first DS18B20 probe on the OneWire bus, in degrees Celsius."""
    import ds18x20
    import onewire
    from machine import Pin

    bus = onewire.OneWire(Pin(DS18B20_PIN))
    sensor = ds18x20.DS18X20(bus)
    roms = sensor.scan()
    if not roms:
        raise OSError(f"no DS18B20 found on pin {DS18B20_PIN}")
    sensor.convert_temp()
    time.sleep_ms(750)  # 12-bit conversion takes up to 750 ms.
    return sensor.read_temp(roms[0])


def _mean_adc_counts(adc, samples=ADC_SAMPLES):
    """Average ADC counts. ESP32 ADCs return roughly 0-4095 at 12 bits."""
    total = 0
    for _ in range(samples):
        total += adc.read()
    return total / samples


def measure_blank_counts():
    """Measure detector counts through medium only (the blank, I0)."""
    from machine import ADC, Pin

    led = Pin(LED_PIN, Pin.OUT)
    detector = ADC(Pin(PHOTODIODE_ADC_PIN))
    detector.atten(ADC.ATTN_11DB)  # ~0-3.3 V range; verify with your board.
    led.value(1)
    try:
        time.sleep_ms(200)  # let the LED and detector settle.
        counts = _mean_adc_counts(detector)
    finally:
        led.value(0)
    if counts <= 0:
        raise RuntimeError("blank intensity is zero; check the LED and photodiode")
    return counts


def read_photodiode_od(blank_counts):
    """Measure the culture and return OD750 = log10(I0 / I).

    Raises:
        RuntimeError: if the detector sees no light or the sample is brighter
            than the blank, so no OD is recorded.
    """
    import math

    from machine import ADC, Pin

    led = Pin(LED_PIN, Pin.OUT)
    detector = ADC(Pin(PHOTODIODE_ADC_PIN))
    detector.atten(ADC.ATTN_11DB)
    led.value(1)
    try:
        time.sleep_ms(200)
        sample_counts = _mean_adc_counts(detector)
    finally:
        led.value(0)
    if sample_counts <= 0:
        raise RuntimeError("sample intensity is zero; check the LED and photodiode")
    if sample_counts > blank_counts:
        raise RuntimeError("sample is brighter than the blank; retake the blank")
    return math.log10(blank_counts / sample_counts)


def adc_counts_to_board_voltage(counts):
    """Convert averaged ADC counts to the PH-4502C output voltage."""
    pin_volts = counts * ADC_VREF_V / ADC_MAX_COUNTS
    return pin_volts / PH_DIVIDER_RATIO


def read_analog_ph():
    """Read the analog pH probe; refuses to invent values without calibration."""
    from machine import ADC, Pin

    if PH_SLOPE_PH_PER_VOLT is None or PH_OFFSET_PH is None:
        print("WARNING: analog pH calibration is not set; skipping pH")
        raise RuntimeError("pH calibration is not set; run a two-point calibration")
    adc = ADC(Pin(PH_ADC_PIN))
    adc.atten(ADC.ATTN_11DB)
    board_volts = adc_counts_to_board_voltage(_mean_adc_counts(adc))
    return PH_SLOPE_PH_PER_VOLT * board_volts + PH_OFFSET_PH


def _scd4x_command(i2c, command):
    """Send a two-byte command word to the SCD4x."""
    i2c.writeto(SCD4X_I2C_ADDRESS, bytes((command >> 8, command & 0xFF)))


def _crc8(data):
    """Sensirion CRC-8 (polynomial 0x31, init 0xFF) over two data bytes."""
    crc = 0xFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x31) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def read_scd4x_co2():
    """Read CO2 in ppm from an SCD4x over I2C. Restarting the periodic
    measurement on every call is a stub shortcut; production firmware should
    start it once and poll the data-ready flag."""
    from machine import I2C, Pin

    i2c = I2C(0, sda=Pin(I2C_SDA_PIN), scl=Pin(I2C_SCL_PIN), freq=100000)
    try:
        _scd4x_command(i2c, SCD4X_STOP_PERIODIC_MEASUREMENT)
    except OSError:
        # The sensor may already be idle; stopping is best-effort.
        pass
    time.sleep_ms(500)
    _scd4x_command(i2c, SCD4X_START_PERIODIC_MEASUREMENT)
    time.sleep(5)  # first periodic result is available after about 5 s.
    _scd4x_command(i2c, SCD4X_READ_MEASUREMENT)
    time.sleep_ms(1)  # the read-measurement command needs about 1 ms.
    data = i2c.readfrom(SCD4X_I2C_ADDRESS, 9)  # CO2, temperature, humidity words.
    if _crc8(data[0:2]) != data[2]:
        raise OSError("SCD4x CO2 CRC mismatch")
    return (data[0] << 8) | data[1]


def publish_reading(quantity, unit, reader):
    """Read one sensor and POST one record; a dead sensor does not stop the rest."""
    try:
        value = reader()
    except (OSError, RuntimeError, ValueError) as error:
        print("sensor error:", quantity, error)
        return
    post_reading(make_record(quantity, value, unit))


def main():
    """Connect, take a blank, then publish the four sensor readings forever."""
    connect_wifi()
    sync_clock()
    blank_counts = measure_blank_counts()

    def sample_od():
        return read_photodiode_od(blank_counts)

    readers = (
        ("temperature", "°C", read_ds18b20_temperature),
        ("ph", "pH", read_analog_ph),
        ("optical_density", "OD750", sample_od),
        ("co2_ppm", "ppm", read_scd4x_co2),
    )
    while True:
        for quantity, unit, reader in readers:
            publish_reading(quantity, unit, reader)
        time.sleep(READ_INTERVAL_S)


if __name__ == "__main__":
    # Hardware I/O happens only when the file is run on the device.
    main()