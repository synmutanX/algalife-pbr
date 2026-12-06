# PBR data format

**What this is:** the open format for one photobioreactor reading, and how this
repository stores and exchanges it as JSON, CSV, and SQLite.
**Who it is for:** schools, cooperatives, and reviewers who want to read or check the
data without reading the Python code.

The machine-readable definition is in [`data-schema.json`](data-schema.json)
(JSON Schema draft 2020-12). The Python model is `pbr.schema.ReadingRecord`, and the
SQLite store is `pbr.storage.ReadingStore`.

## One reading, eight fields

The format is long and tidy: one row is one reading of one quantity at one time.

| Field | Type | Required | Meaning |
| --- | --- | --- | --- |
| `timestamp` | string | yes | Reading time in ISO 8601. Stored and exported as UTC with a `Z` suffix, e.g. `2026-01-01T00:00:00Z`. Naive timestamps are rejected. |
| `device_id` | string | yes | Name of the reactor or logger, e.g. `demo-01`. |
| `quantity` | string | yes | What was measured, e.g. `optical_density`, `temperature`, `ph`, `light`, `co2_ppm`. |
| `value` | number | yes | The number itself. It must be finite; `NaN` and infinity are rejected. |
| `unit` | string | yes | Unit label, e.g. `OD750`, `°C`, `pH`, `µmol m-2 s-1`, `ppm`. |
| `source` | string | yes | `simulated` or `measured`. The field has no default. |
| `calibration_id` | string or null | no | Name of the calibration used, or null when the quantity was not calibrated. |
| `firmware_version` | string | yes | Firmware or simulator version that produced the reading. |

Unknown fields are rejected. New quantities do not need a schema change: add a record
with the new `quantity` name and a clear `unit`.

Units are display labels, not a controlled vocabulary such as UCUM. Keep the same
label for the same quantity within a device so charts and comparisons stay honest.

## `source` is not optional

The `source` field is what makes the data checkable:

- `source = "simulated"` means the value came from `pbr.model`, the illustrative
  growth simulator. It is not a measurement of a real culture.
- `source = "measured"` means the value came from a physical sensor.

A record without `source` is invalid and is rejected at every entry point (model,
JSON import, CSV import, and SQLite insert). This is deliberate: a reader must never
have to guess whether a number came from a real reactor.

No hardware has been built or tested in this repository yet, so this repository does
not contain measured records. Any example or demo record here is simulated.

For simulated records, `firmware_version` identifies the simulator version (for
example `sim-0.1.0`), not a device firmware.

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
    "calibration_id": "cal-od-placeholder",
    "firmware_version": "sim-0.1.0"
  }
]
```

`ReadingStore.export_json(path)` writes this array. `ReadingStore.import_json(path)`
reads it back and validates every record.

## CSV

The CSV form has one header row with these columns, in this order:

```
timestamp,device_id,quantity,value,unit,source,calibration_id,firmware_version
```

A row exported by `ReadingStore.export_csv` looks like:

```
2026-01-01T00:00:00Z,demo-01,optical_density,0.12,OD750,simulated,cal-od-placeholder,sim-0.1.0
```

A null `calibration_id` is an empty field. The file is UTF-8. Extra columns are
ignored on import, but every column above must be present. `ReadingStore.import_csv`
validates each row and reports the line number when a row is invalid.

## SQLite

`ReadingStore` keeps one table:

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
```

`id` is an internal row number and is not part of the open format. Timestamps are
stored as canonical UTC strings, which also makes them sort chronologically.
`ReadingStore.query()` can filter by `device_id`, `quantity`, and an inclusive time
range, and can cap the result with `limit`. Rows are returned oldest first.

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
    store.export_json("readings.json")
    store.export_csv("readings.csv")
```

## Round trip

Inserting, exporting, and importing back gives equal records. The tests check this for
both JSON and CSV, including a null calibration and a non-ASCII unit. The exports are
plain files, so another program does not need this repository to read them, but it
must follow the same field rules to be accepted on import.