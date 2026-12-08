# PBR data format

**What this is:** the open format for photobioreactor readings and harvest
events, and how this repository stores and exchanges them as JSON, CSV, and
SQLite.
**Who it is for:** schools, cooperatives, and reviewers who want to read or check the
data without reading the Python code.

The machine-readable definition for readings is in
[`data-schema.json`](data-schema.json) (JSON Schema draft 2020-12); harvest
events use [`harvest-schema.json`](harvest-schema.json). The Python models are
`pbr.schema.ReadingRecord` and `pbr.schema.HarvestRecord`, and the SQLite store
is `pbr.storage.ReadingStore`.

## One reading, eight fields

The format is long and tidy: one row is one reading of one quantity at one time.

| Field | Type | Required | Meaning |
| --- | --- | --- | --- |
| `timestamp` | string | yes | Reading time in ISO 8601, always UTC with a `Z` suffix, e.g. `2026-01-01T00:00:00Z`. Naive timestamps are rejected. |
| `device_id` | string | yes | Name of the reactor or logger, e.g. `demo-01`. |
| `quantity` | string | yes | Physical quantity, e.g. `optical_density`, `temperature`, `ph`, `light`, `co2_ppm`. |
| `value` | number | yes | The number itself. It must be finite; `NaN` and infinity are rejected. |
| `unit` | string | yes | Unit label, e.g. `OD750`, `°C`, `pH`, `µmol m-2 s-1`, `ppm`. |
| `source` | string | yes | `simulated` or `measured`. The field has no default. |
| `calibration_id` | string or null | no | Identifier of the calibration used, or null when the quantity was not calibrated. |
| `firmware_version` | string | yes | Firmware or simulator version that produced the reading. |

Unknown fields are rejected. New quantities do not need a schema change: add a record
with the new `quantity` name and a clear `unit`.

Units are display labels, not a controlled vocabulary such as UCUM. Keep the same
label for the same quantity within a device so charts and comparisons stay honest.

## `source` is not optional

The `source` field records the declared provenance of each value:

- `source = "simulated"` means the value came from `pbr.model`, the illustrative
  growth simulator. It is not a measurement of a real culture.
- `source = "measured"` means the value came from a physical sensor.

A record without `source` is invalid and is rejected at every entry point (model
validation, JSON import, CSV import, and the SQLite `CHECK` constraint). This is
deliberate: a reader must not have to guess whether a number is declared
simulated or measured.

No hardware has been built or tested for this project yet, so no record here is
a real measurement. Every example and demo record is simulated. The tests also
build synthetic records with `source="measured"` to check the format, but those
are fixtures, not measurements.

For simulated records, `firmware_version` identifies the simulator version (for
example `sim-0.1.0`), not a device firmware. `python -m pbr simulate` writes
`calibration_id` as null (empty in CSV), because simulated values come from the
model, not a calibrated sensor.

## JSON

The JSON form is an array of reading objects. An empty export is `[]`.

```json
[
  {
    "timestamp": "2026-01-01T00:00:00Z",
    "device_id": "demo-01",
    "quantity": "optical_density",
    "value": 0.12,
    "unit": "OD750",
    "source": "simulated",
    "calibration_id": null,
    "firmware_version": "sim-0.1.0"
  }
]
```

`ReadingStore.export_json(path)` writes this array for public-tier devices only,
which is the public export. Pass `public_only=False` to include every device
and make a full local backup. `ReadingStore.import_json(path)` reads it back and
validates every record.

## CSV

The CSV form has one header row with these columns, in this order:

```
timestamp,device_id,quantity,value,unit,source,calibration_id,firmware_version
```

A row exported by `ReadingStore.export_csv` looks like:

```
2026-01-01T00:00:00Z,demo-01,optical_density,0.12,OD750,simulated,,sim-0.1.0
```

A null `calibration_id` is an empty field. The file is UTF-8. Extra columns are
ignored on import, but every column above must be present. `ReadingStore.import_csv`
validates each row and reports the line number when a row is invalid.

`ReadingStore.export_csv(path)` also defaults to public-tier devices only, like the
JSON export. Pass `public_only=False` for a full local backup.

`ReadingStore` keeps four tables:

```sql
CREATE TABLE readings (
    id INTEGER PRIMARY KEY,
    timestamp TEXT NOT NULL,
    device_id TEXT NOT NULL,
    quantity TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('simulated', 'measured')),
    calibration_id TEXT,
    firmware_version TEXT NOT NULL
);
CREATE TABLE harvests (
    id INTEGER PRIMARY KEY,
    timestamp TEXT NOT NULL,
    device_id TEXT NOT NULL,
    wet_mass_g REAL NOT NULL,
    dry_mass_g REAL,
    method TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('simulated', 'measured'))
);
CREATE TABLE devices (
    device_id TEXT PRIMARY KEY,
    sharing_tier TEXT NOT NULL DEFAULT 'private'
        CHECK (sharing_tier IN ('private', 'cooperative', 'public')),
    area_code TEXT
);
CREATE TABLE consents (
    id INTEGER PRIMARY KEY,
    device_id TEXT NOT NULL,
    sharing_tier TEXT NOT NULL
        CHECK (sharing_tier IN ('private', 'cooperative', 'public')),
    changed_at TEXT NOT NULL,
    changed_by TEXT NOT NULL
);
```

`id` is an internal row number and is not part of the open format. Timestamps are
stored in a fixed-width canonical UTC form (six fractional digits, always
present), so text comparison is chronological. JSON and CSV exports use the
shorter form, dropping `.000000` when the fraction is zero.

`devices` stores each device's sharing tier and optional coarse area code.
`sharing_tier` is one of `private`, `cooperative`, or `public`; a device with no
row is private. `area_code` is free text such as a district code, never GPS
coordinates. `consents` stores one row for every tier change: the new tier, the
UTC time, and a self-declared `changed_by` name. Consent timestamps use the same
fixed-width canonical UTC form as readings.

`ReadingStore.set_sharing_tier()` validates the tier and a non-empty name,
preserves the area code, and appends one consent row in the same transaction.
`get_sharing_tier()` returns `private` when no row exists. `set_area_code()`
trims the text and turns empty text into `None`; text longer than 64 characters
or containing control characters raises `ValueError`. It preserves the tier.
`get_area_code()` returns `None` when the device has no area code. `consents()`
returns records oldest first and can filter by `device_id`. `withdraw()` deletes
a device's readings, harvests, device row, and consent records, and returns the
deleted reading and harvest counts.

Opening an older database migrates a `devices(device_id, published)` table
automatically: `published = 1` becomes public, `published = 0` becomes private,
and the old column is dropped. The migration creates no consent rows, because
the old flag kept no consent history.

`ReadingStore.query()` can filter by `device_id`, `quantity`, and an inclusive time
range, and can cap the result with `limit`. Rows are returned oldest first. It
does not filter on sharing tier by default; pass `public_only=True` to return
only public-tier devices.

## Example

```python
from pbr.schema import ReadingRecord
from pbr.storage import ReadingStore

reading = ReadingRecord(
    timestamp="2026-01-01T00:00:00Z",
    device_id="demo-01",
    quantity="optical_density",
    value=0.12,
    unit="OD750",
    source="simulated",
    calibration_id=None,
    firmware_version="sim-0.1.0",
)

with ReadingStore("pbr.db") as store:
    store.insert(reading)
    same = store.query(device_id="demo-01", quantity="optical_density")
    # public_only=False exports every device: a full local backup.
    store.export_json("readings.json", public_only=False)
    store.export_csv("readings.csv", public_only=False)
```

## Round trip

Inserting, exporting with `public_only=False`, and importing back gives equal
records. The tests check this for both JSON and CSV, including a null calibration
and a non-ASCII unit. The exports are plain files, so another program does not
need this repository to read them, but it must follow the same field rules to be
accepted on import.

## Harvest events

A harvest event records biomass removed from a reactor. It is a separate record
type, defined in [`harvest-schema.json`](harvest-schema.json) and the Python
model `pbr.schema.HarvestRecord`; `pbr.harvest.harvests_from_simulation()`
creates simulated events when a growth run crosses a biomass threshold.

| Field | Type | Required | Meaning |
| --- | --- | --- | --- |
| `timestamp` | string | yes | Harvest time in ISO 8601, always UTC with a `Z` suffix. Naive timestamps are rejected. |
| `device_id` | string | yes | Name of the reactor the biomass came from. |
| `wet_mass_g` | number | yes | Wet mass collected, in grams. Must be finite and greater than 0. |
| `dry_mass_g` | number or null | no | Dry mass, in grams. Null when it was not determined; when given it must be finite, greater than 0, and no larger than `wet_mass_g`. |
| `method` | string | yes | How the harvest was taken, e.g. `simulated_threshold`. |
| `source` | string | yes | `simulated` or `measured`. The field has no default. |

The `source` rule is the same as for readings: a harvest without it is invalid
and is rejected at every entry point.

The JSON form is an array of harvest objects:

```json
[
  {
    "timestamp": "2026-01-01T00:00:00Z",
    "device_id": "demo-01",
    "wet_mass_g": 2.5,
    "dry_mass_g": 0.5,
    "method": "simulated_threshold",
    "source": "simulated"
  }
]
```

The CSV form has one header row with exactly these columns:

```
timestamp,device_id,wet_mass_g,dry_mass_g,method,source
```

Two exported rows, the second without a dry mass:

```
2026-01-01T00:00:00Z,demo-01,2.5,0.5,simulated_threshold,simulated
2026-01-02T00:00:00Z,demo-01,2.5,,simulated_threshold,simulated
```

A null `dry_mass_g` is an empty field in CSV and `null` in JSON. `ReadingStore`
reads and writes harvest events with `add_harvest()`, `add_harvests()`,
`harvests()`, `count_harvests()`, `export_harvests_json()`,
`export_harvests_csv()`, `import_harvests_json()`, and `import_harvests_csv()`.
The exports default to public-tier devices only, like the reading exports.

`withdraw()` deletes a device's harvest records together with its readings,
sharing setting, and consent records, and returns both deleted counts.
