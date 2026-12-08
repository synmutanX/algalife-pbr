# Data governance

**What this is:** how AlgaLife stores your reactor data, what "published" means, and how
to withdraw data.
**Who it is for:** the person who runs a reactor and decides what to share.

## Your data stays local

The data belongs to whoever runs the reactor. It lives in a local SQLite file,
`pbr.db` by default. Nothing is uploaded automatically, and publishing does not upload
anything. The file is a normal file: you can copy it, back it up, or move it like any
other document.

You can choose to send data elsewhere. For example, `python -m pbr simulate --post`
sends readings, and harvest events when you simulate them, to an API you name. That is a
separate, explicit choice. It is not part of publishing.

## Private by default

Every device is private when it first appears. Publishing is opt-in: you run one command
to mark one device as published. "Published" is a local flag in the `devices` table of
your SQLite file. It is not an upload and it is not a licence. It decides one thing:
whether the public export views include that device's readings and harvests.

Publishing is not access control. The local API has no authentication, so anyone who can
reach it can ask for a device by id, whether that device is published or not. Run the API
on `127.0.0.1` (the default) or on a trusted local network. Do not expose it to the
public internet.

## What changes when you publish

These public export views include published devices only:

- `GET /readings` with no `device_id`
- `GET /harvests` with no `device_id`
- `GET /export.csv`
- `ReadingStore.export_json(...)` with its default `published_only=True`
- `ReadingStore.export_csv(...)` with its default `published_only=True`
- `ReadingStore.export_harvests_json(...)` with its default `published_only=True`
- `ReadingStore.export_harvests_csv(...)` with its default `published_only=True`

These views stay local or owner views and show every device, published or not:

- `GET /readings?device_id=X`
- `GET /harvests?device_id=X`
- `GET /devices`, with `"published": true` or `"published": false` for each device
- the dashboard
- `python -m pbr report`

`ReadingStore.query()` also returns all devices unless you pass `published_only=True`;
`ReadingStore.harvests()` follows the same default. For a full local backup, pass
`published_only=False` to any export method, or copy the SQLite file.

## Commands

```bash
python -m pbr publish demo-01 --db pbr.db
python -m pbr unpublish demo-01 --db pbr.db
python -m pbr withdraw demo-01 --db pbr.db
python -m pbr withdraw demo-01 --db pbr.db --yes
python -m pbr simulate --device demo-01 --days 7 --db pbr.db --publish
```

Harvest records are device data and follow the same rules: they stay private until the
device is published, per-device harvest queries are owner views, and `withdraw` deletes
them. Record and list them with `python -m pbr harvest add` and
`python -m pbr harvest list`; details are in [harvests.md](harvests.md).

`--db pbr.db` is the default for `publish`, `unpublish`, and `withdraw`; it is shown here
so the file is clear. `simulate` stores readings, and any simulated harvest events, only
when you pass `--db`. To store a new simulation and publish it in one step, add
`--publish`. The command then marks the device published and appends `; device published`
to its output line. `--publish` needs `--db`: without it the command exits 1 with
`error: --publish requires --db; publishing is a local database setting` and does not
simulate.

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
device 'demo-01': delete all readings, harvests, and the publish setting? This cannot be undone. [y/N]
```

Answer `y` or `yes` to delete. Any other answer prints
`device 'demo-01': cancelled; nothing was deleted`, exits 0, and leaves the data in
place. `--yes` skips the question; use it in scripts and unattended runs. If stdin is
closed, `withdraw` prints an error, exits 1, and deletes nothing. The command block above
shows the same `withdraw` with and without `--yes`.

After confirmation, `withdraw` prints:

```text
device 'demo-01': withdrew 676 readings, 0 harvests, and its publish setting
```

The counts are the numbers of readings and harvest records actually deleted, so they can
differ. An unknown device deletes 0 readings and 0 harvests and still exits 0.

These commands need an existing database. If the file is missing, they print
`error: database pbr.db does not exist` (with the path you gave) to stderr, exit 1, and
do not create the file.

## Withdrawal is permanent

`withdraw` is local and permanent. After you confirm, it deletes that device's readings,
harvest records, and its publish flag in one transaction. It cannot be undone, and it does
not touch other devices.

Withdrawal cannot recall copies. Any CSV or JSON file you exported, any screenshot, or any
data you sent to another person stays where it is. Keep a backup before withdrawing: a
full local backup with every device, published or not, or a plain file copy of `pbr.db`.

```python
from pbr.storage import ReadingStore

with ReadingStore("pbr.db") as store:
    store.export_json("backup.json", published_only=False)
```

## Licence and honesty

The data licence is chosen by the owner. This repository suggests CC-BY-4.0 for data but
has not decided it. Only publish data you have the right to publish. Publishing a device
does not grant a licence by itself.

Simulated readings and harvest records stay labelled `source="simulated"` in every export.
Publishing does not turn simulated data into measured data. No physical reactor has been
built or tested, and every example and demo record is simulated. Keep the label when you
share a file.

## Worked example

This example uses a new `pbr.db`. It simulates a private device, checks that the public
export is empty, publishes the device, checks that readings appear, then withdraws it.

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

4. Publish `demo-01` and ask again. The 676 simulated readings now appear.

   ```bash
   python -m pbr publish demo-01 --db pbr.db
   curl http://127.0.0.1:8000/export.csv
   ```

5. Withdraw the device. It asks for confirmation; `--yes` answers for this
   non-interactive example. Its readings, harvest records, and publish flag are deleted
   locally.

   ```bash
   python -m pbr withdraw demo-01 --db pbr.db --yes
   ```

The next public CSV has the header and no reading rows again.
