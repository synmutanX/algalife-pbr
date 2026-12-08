# Data governance

**What this is:** how AlgaLife stores your reactor data, what the three sharing tiers mean, and how to withdraw data.
**Who it is for:** the person who runs a reactor and decides what to share.

## Your data stays local

The data belongs to whoever runs the reactor. It lives in a local SQLite file,
`pbr.db` by default. Nothing is uploaded automatically, and choosing a sharing tier
does not upload anything. The file is a normal file: you can copy it, back it up, or
move it like any other document.

You can choose to send data elsewhere. For example, `python -m pbr simulate --post`
sends readings, and harvest events when you simulate them, to an API you name. That is
a separate, explicit choice. It is not part of sharing.

## Private by default

Every device is private when it first appears. Sharing is opt-in. Each device has one
sharing tier, stored in the local `devices` table. It is not an upload and not a
licence. It decides whether public export views include that device's readings and
harvests, and whether its harvests are counted in area aggregates.

| Tier | In public exports? | In area aggregates? | Meaning |
| --- | --- | --- | --- |
| `private` | no | no | The default. Only local views and owner views show the device. |
| `cooperative` | no | yes | Shared within a cooperative. Its harvests are counted in area aggregate views when it has an area code. |
| `public` | yes | yes | The device's readings and harvests can appear in public exports. Its harvests are counted in area aggregates when it has an area code. |

Private devices never appear in public exports and are never counted in area
aggregates. Cooperative devices are counted in area aggregates but never appear in
public exports. A sharing tier is a local label: it does not send data anywhere.

A sharing tier is not access control. The local API has no authentication, so anyone
who can reach it can ask for a device by id, whatever its tier. Run the API on
`127.0.0.1` (the default) or on a trusted local network. Do not expose it to the
public internet.

## What changes when a device is public

These public export views include public-tier devices only:

- `GET /readings` with no `device_id`
- `GET /harvests` with no `device_id`
- `GET /export.csv`
- `ReadingStore.export_json(...)` with its default `public_only=True`
- `ReadingStore.export_csv(...)` with its default `public_only=True`
- `ReadingStore.export_harvests_json(...)` with its default `public_only=True`
- `ReadingStore.export_harvests_csv(...)` with its default `public_only=True`

These views stay local or owner views and show every device, whatever its tier:

- `GET /readings?device_id=X`
- `GET /harvests?device_id=X`
- `GET /devices`, which lists each device with its `sharing_tier` and `area_code`
- the dashboard
- `python -m pbr report`
- `python -m pbr harvest list`

Area aggregates are a separate group view, not a public export. They include
cooperative and public devices that have an area code, and return only totals for a
whole group, never device ids or per-device rows. See
[harvests.md](harvests.md#area-aggregates).

`ReadingStore.query()` and `ReadingStore.harvests()` return every tier by default;
pass `public_only=True` to return only public-tier devices. For a full local backup
that includes private and cooperative devices, pass `public_only=False` to any export
method, or copy the SQLite file.

## Coarse area codes

A device may have an optional `area_code`: free text such as a district code, for
example `ID-JB-01`. It is a coarse label for group views, not a location. Never put
GPS coordinates or a precise address in it.

The value is trimmed. It may be at most 64 characters. Empty or whitespace-only text
clears it to not set. An area code change does not change the sharing tier, but it does
change how the device's harvests are grouped in later aggregate runs: aggregates use the
device's current area code.

A group is one area code in one week or month. Only cooperative and public devices with
an area code are counted; private devices and devices without an area code are excluded.
Groups with fewer than 5 distinct devices are suppressed entirely, so their totals are
not returned. The minimum is adjustable but must be at least 2.

Read the totals with the CLI or the local API:

```bash
python -m pbr aggregate --area ID-JB-01 --period month --db pbr.db
curl -s 'http://127.0.0.1:8000/aggregates?area=ID-JB-01&period=month'
```

On the command line, `--area` and `--period` are required. `--period` is `week` or
`month`; weeks are ISO weeks and months are calendar months, both in UTC. Period keys
look like `2026-W01` and `2026-01`. Add `--min-devices K` (or `min_devices=K` on the
endpoint) to change the minimum; the default is 5. On the HTTP endpoint `area` is
optional: leave it out to report all areas. The aggregate is a group view, not a public
row export: it returns totals, never device ids or per-device rows. The exact output and
JSON shape are in [harvests.md](harvests.md#area-aggregates).

## Consent records

Every tier change appends a consent record to the local `consents` table. The record
holds the device id, the new tier, the UTC time, and a `changed_by` name. The name is
self-declared text; it is not authentication and is not checked against an account.
The default is `owner`.

Changing only the area code does not append a consent record, because the tier did not
change. Consent records stay in the local database and are deleted by `withdraw`.

Read the current tier and consent history from Python:

```python
from pbr.storage import ReadingStore

with ReadingStore("pbr.db") as store:
    print(store.get_sharing_tier("demo-01"))  # private when no row exists
    print(store.get_area_code("demo-01"))  # None when not set
    for consent in store.consents(device_id="demo-01"):
        print(consent.changed_at, consent.sharing_tier, consent.changed_by)
```

`store.consents()` returns records oldest first. With no `device_id` it returns every
device's records. `store.set_sharing_tier(device_id, tier, changed_by="owner")` and
`store.set_area_code(device_id, area_code)` make changes from Python.

## Commands

Set a tier (`private`, `cooperative`, or `public`), an area code, or both with
`share`. At least one of `--tier` and `--area-code` is required. `--changed-by NAME`
records who made the change; it defaults to `owner`.

Examples use an existing `pbr.db` with no row for `demo-01`, in order:

```bash
python -m pbr share demo-01 --tier public --db pbr.db
```

```text
device 'demo-01': sharing tier public; area_code not set; consent recorded by 'owner'
```

```bash
python -m pbr share demo-01 --area-code ID-JB-01 --db pbr.db
```

```text
device 'demo-01': area_code ID-JB-01; sharing tier unchanged at 'public'
```

```bash
python -m pbr share demo-01 --tier cooperative --area-code ID-JB-01 --db pbr.db
```

```text
device 'demo-01': sharing tier cooperative; area_code ID-JB-01; consent recorded by 'owner'
```

An empty `--area-code ''` clears the area code. Changing only the area code does not
append a consent record.

`publish` and `unpublish` still work, but they are aliases: `publish` sets the public
tier and `unpublish` sets the private tier. Both accept `--changed-by NAME`, default to
`owner`, and append a consent record. Use `share` when you need `cooperative` or an
area code.

```bash
python -m pbr publish demo-01 --db pbr.db
python -m pbr unpublish demo-01 --db pbr.db
python -m pbr withdraw demo-01 --db pbr.db
python -m pbr withdraw demo-01 --db pbr.db --yes
python -m pbr simulate --device demo-01 --days 7 --db pbr.db --publish
```

`publish` prints:

```text
device 'demo-01': published; its readings can appear in public exports
```

`unpublish` prints:

```text
device 'demo-01': unpublished; excluded from public exports
```

`withdraw` asks for confirmation first:

```text
device 'demo-01': delete all readings, harvests, sharing setting, and consent records? This cannot be undone. [y/N]
```

Answer `y` or `yes` to delete. Any other answer prints
`device 'demo-01': cancelled; nothing was deleted`, exits 0, and leaves the data in
place. `--yes` skips the question; use it in scripts and unattended runs. If stdin is
closed, `withdraw` prints an error, exits 1, and deletes nothing. The command block
above shows the same `withdraw` with and without `--yes`.

After confirmation, `withdraw` prints:

```text
device 'demo-01': withdrew 676 readings, 0 harvests, and its sharing and consent records
```

The counts are the numbers of readings and harvest records actually deleted, so they
can differ. An unknown device deletes 0 readings and 0 harvests and still exits 0.

`share`, `publish`, `unpublish`, and `withdraw` need an existing database. If the file
is missing, they print `error: database pbr.db does not exist` (with the path you gave)
to stderr, exit 1, and do not create the file.

Harvest records are device data and follow the same rules: they stay out of public
exports unless the device is in the public tier, per-device harvest queries are owner
views, and `withdraw` deletes them. Record and list them with `python -m pbr harvest add`
and `python -m pbr harvest list`; details are in [harvests.md](harvests.md).

`--db pbr.db` is the default for `share`, `publish`, `unpublish`, and `withdraw`; it
is shown here so the file is clear. `simulate` stores readings, and any simulated
harvest events, only when you pass `--db`. To store a new simulation and make it
public in one step, add `--publish`. The command then sets the public tier and appends
`; device published` to its output line. `--publish` needs `--db`: without it the
command exits 1 with
`error: --publish requires --db; publishing is a local database setting` and does not
simulate.

## Migration from older databases

A database created by an older version has a `devices(device_id, published)` table
instead of `sharing_tier`. Opening it with the current store migrates it automatically,
in one transaction. A row with `published = 1` becomes `public`; a row with
`published = 0` becomes `private`; a device with no row stays private. The old
`published` column is dropped.

No consent records are invented for the migration: there was no consent history to
preserve. The first tier change after migration appends a record. Reopening an already
migrated database is safe.

## Withdrawal is permanent

`withdraw` is local and permanent. After you confirm, it deletes that device's
readings, harvest records, sharing setting, and consent records in one transaction. It
cannot be undone, and it does not touch other devices.

Withdrawal cannot recall copies. Any CSV or JSON file you exported, any screenshot, or
any data you sent to another person stays where it is. Keep a backup before
withdrawing: a full local backup with every device, whatever its tier, or a plain file
copy of `pbr.db`.

```python
from pbr.storage import ReadingStore

with ReadingStore("pbr.db") as store:
    store.export_json("backup.json", public_only=False)
```

## Licence and honesty

The data licence is chosen by the owner. This repository suggests CC-BY-4.0 for data
but has not decided it. Only set a device to public if you have the right to publish
its data. Setting a device to public does not grant a licence by itself.

Simulated readings and harvest records stay labelled `source="simulated"` in every
export. Setting a device to public does not turn simulated data into measured data. No
physical reactor has been built or tested, and every example and demo record is
simulated. Keep the label when you share a file.

## Worked example

This example uses a new `pbr.db`. It simulates a private device, checks that the public
export is empty, sets the device to the public tier, checks that readings appear, then
withdraws it.

1. Simulate. There is no `--publish`, so `demo-01` stays private.

   ```bash
   python -m pbr simulate --device demo-01 --days 7 --db pbr.db
   ```

2. Start the local API in another terminal.

   ```bash
   python -m pbr serve --db pbr.db
   ```

3. Ask for the public CSV. It has a header and no reading rows.

   ```bash
   curl http://127.0.0.1:8000/export.csv
   ```

4. Set `demo-01` to the public tier and ask again. The 676 simulated readings now
   appear. The older `python -m pbr publish demo-01 --db pbr.db` does the same thing
   and prints its alias message.

   ```bash
   python -m pbr share demo-01 --tier public --db pbr.db
   curl http://127.0.0.1:8000/export.csv
   ```

5. Withdraw the device. It asks for confirmation; `--yes` answers for this
   non-interactive example. Its readings, harvest records, sharing setting, and
   consent records are deleted locally.

   ```bash
   python -m pbr withdraw demo-01 --db pbr.db --yes
   ```

The next public CSV has the header and no reading rows again.