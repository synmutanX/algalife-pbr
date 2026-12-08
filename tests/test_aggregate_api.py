"""Tests for the area harvest aggregate HTTP endpoint."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pbr.api import create_app
from pbr.schema import HarvestRecord
from pbr.storage import ReadingStore

GROUP_KEYS = {
    "area_code",
    "period",
    "devices",
    "harvests",
    "wet_mass_g",
    "dry_mass_g",
    "dry_mass_recorded",
    "harvests_simulated",
    "harvests_measured",
}
REPORT_KEYS = {"area_code", "period", "min_devices", "groups", "suppressed_groups"}


def harvest(
    device_id: str,
    *,
    timestamp: str = "2026-01-15T12:00:00Z",
    wet_mass_g: float = 10.0,
    dry_mass_g: float | None = 2.0,
    source: str = "simulated",
) -> HarvestRecord:
    return HarvestRecord(
        timestamp=timestamp,
        device_id=device_id,
        wet_mass_g=wet_mass_g,
        dry_mass_g=dry_mass_g,
        method="simulated_threshold",
        source=source,
    )


def seed(
    db_path: Path,
    *,
    harvests: Iterable[HarvestRecord] = (),
    devices: Iterable[tuple[str, str, str | None]] = (),
) -> None:
    """Insert harvests, then set each device's sharing tier and area code."""
    with ReadingStore(db_path) as store:
        store.add_harvests(harvests)
        for device_id, tier, area_code in devices:
            store.set_sharing_tier(device_id, tier)
            store.set_area_code(device_id, area_code)


def seed_group(
    db_path: Path,
    prefix: str,
    count: int,
    *,
    area: str = "ID-JB-01",
    tier: str = "public",
    harvests_per_device: int = 1,
    wet_mass_g: float = 10.0,
    dry_mass_g: float | None = 2.0,
) -> None:
    devices = [(f"{prefix}-{index}", tier, area) for index in range(count)]
    harvests = [
        harvest(device_id, wet_mass_g=wet_mass_g, dry_mass_g=dry_mass_g)
        for device_id, _, _ in devices
        for _ in range(harvests_per_device)
    ]
    seed(db_path, harvests=harvests, devices=devices)


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "pbr.db"


@pytest.fixture
def client(db_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path)) as test_client:
        yield test_client


def test_area_month_report_returns_exact_payload(client: TestClient, db_path: Path) -> None:
    seed(
        db_path,
        harvests=[
            harvest(
                "dev-01",
                timestamp="2026-01-05T08:00:00Z",
                wet_mass_g=10.0,
                dry_mass_g=2.0,
            ),
            harvest(
                "dev-02",
                timestamp="2026-01-20T09:30:00Z",
                wet_mass_g=20.0,
                dry_mass_g=None,
                source="measured",
            ),
        ],
        devices=[
            ("dev-01", "public", "ID-JB-01"),
            ("dev-02", "cooperative", "ID-JB-01"),
        ],
    )

    response = client.get(
        "/aggregates",
        params={"area": "ID-JB-01", "period": "month", "min_devices": 2},
    )

    assert response.status_code == 200
    assert response.json() == {
        "area_code": "ID-JB-01",
        "period": "month",
        "min_devices": 2,
        "groups": [
            {
                "area_code": "ID-JB-01",
                "period": "2026-01",
                "devices": 2,
                "harvests": 2,
                "wet_mass_g": 30.0,
                "dry_mass_g": 2.0,
                "dry_mass_recorded": 1,
                "harvests_simulated": 1,
                "harvests_measured": 1,
            }
        ],
        "suppressed_groups": 0,
    }


def test_area_filter_returns_only_that_area(client: TestClient, db_path: Path) -> None:
    seed_group(db_path, "java", 2, area="ID-JB-01")
    seed_group(db_path, "bali", 2, area="ID-BA-01")

    java = client.get(
        "/aggregates",
        params={"area": "ID-JB-01", "period": "month", "min_devices": 2},
    ).json()
    bali = client.get(
        "/aggregates",
        params={"area": "ID-BA-01", "period": "month", "min_devices": 2},
    ).json()

    assert java["area_code"] == "ID-JB-01"
    assert [group["area_code"] for group in java["groups"]] == ["ID-JB-01"]
    assert bali["area_code"] == "ID-BA-01"
    assert [group["area_code"] for group in bali["groups"]] == ["ID-BA-01"]


def test_all_areas_response_has_null_area_and_group_areas(
    client: TestClient, db_path: Path
) -> None:
    seed_group(db_path, "bali", 2, area="ID-BA-01")
    seed_group(db_path, "java", 2, area="ID-JB-01")

    response = client.get("/aggregates", params={"period": "month", "min_devices": 2})

    assert response.status_code == 200
    payload = response.json()
    assert payload["area_code"] is None
    assert [group["area_code"] for group in payload["groups"]] == ["ID-BA-01", "ID-JB-01"]
    assert [group["period"] for group in payload["groups"]] == ["2026-01", "2026-01"]
    assert all(set(group) == GROUP_KEYS for group in payload["groups"])


def test_four_devices_are_suppressed_at_default_minimum(
    client: TestClient, db_path: Path
) -> None:
    seed_group(db_path, "dev", 4, harvests_per_device=2)

    response = client.get("/aggregates", params={"area": "ID-JB-01", "period": "month"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["min_devices"] == 5
    assert payload["groups"] == []
    assert payload["suppressed_groups"] == 1


def test_four_devices_with_min_devices_four_return_totals(
    client: TestClient, db_path: Path
) -> None:
    seed_group(db_path, "dev", 4, harvests_per_device=2)

    response = client.get(
        "/aggregates",
        params={"area": "ID-JB-01", "period": "month", "min_devices": 4},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["min_devices"] == 4
    assert payload["suppressed_groups"] == 0
    assert payload["groups"] == [
        {
            "area_code": "ID-JB-01",
            "period": "2026-01",
            "devices": 4,
            "harvests": 8,
            "wet_mass_g": 80.0,
            "dry_mass_g": 16.0,
            "dry_mass_recorded": 8,
            "harvests_simulated": 8,
            "harvests_measured": 0,
        }
    ]


def test_private_devices_are_never_counted(client: TestClient, db_path: Path) -> None:
    seed_group(db_path, "private", 5, tier="private", harvests_per_device=3)

    for min_devices in (5, 2):
        response = client.get(
            "/aggregates",
            params={
                "area": "ID-JB-01",
                "period": "month",
                "min_devices": min_devices,
            },
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["groups"] == []
        assert payload["suppressed_groups"] == 0


def test_min_devices_below_two_is_rejected(client: TestClient) -> None:
    response = client.get(
        "/aggregates",
        params={"area": "ID-JB-01", "period": "month", "min_devices": 1},
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "params",
    [
        {"area": "ID-JB-01"},
        {"area": "ID-JB-01", "period": "day"},
        {"area": "ID-JB-01", "period": "MONTH"},
        {"area": "ID-JB-01", "period": ""},
    ],
)
def test_invalid_or_missing_period_is_rejected(
    client: TestClient, params: dict[str, str]
) -> None:
    response = client.get("/aggregates", params=params)

    assert response.status_code == 422


@pytest.mark.parametrize("area", ["", "   "])
def test_blank_area_is_rejected(client: TestClient, area: str) -> None:
    response = client.get("/aggregates", params={"area": area, "period": "month"})

    assert response.status_code == 422
    assert response.json()["detail"] == "area_code must be a non-empty string"


def test_payload_has_no_device_identity_and_contract_keys(
    client: TestClient, db_path: Path
) -> None:
    seed_group(db_path, "hidden-device", 5, harvests_per_device=2)

    response = client.get("/aggregates", params={"area": "ID-JB-01", "period": "week"})

    assert response.status_code == 200
    assert "device_id" not in response.text
    assert "hidden-device" not in response.text
    payload = response.json()
    assert set(payload) == REPORT_KEYS
    assert payload["period"] == "week"
    assert len(payload["groups"]) == 1
    group = payload["groups"][0]
    assert set(group) == GROUP_KEYS
    assert group["devices"] == 5
    assert group["period"].startswith("2026-W")