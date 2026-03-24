from __future__ import annotations

from dataclasses import dataclass
import unittest

from dku_skill.services.datasets import DatasetsService
from dku_skill.errors import ValidationError


@dataclass
class FakeDatasetListItem:
    name: str
    project_key: str = "DSS_DEV"
    id: str = ""

    def __post_init__(self) -> None:
        if not self.id:
            self.id = self.name


class FakeDatasetSettings:
    def __init__(self, payload: dict[str, object], schema: dict[str, object], metadata: dict[str, object]) -> None:
        self._raw = dict(payload)
        self._schema = dict(schema)
        self._metadata = dict(metadata)
        self.saved = False
        self.schema_saved = False
        self.metadata_saved = False

    def get_raw(self) -> dict[str, object]:
        return dict(self._raw)

    def set_raw(self, raw: dict[str, object]) -> None:
        self._raw = dict(raw)

    def save(self) -> None:
        self.saved = True

    def get_schema(self) -> dict[str, object]:
        return dict(self._schema)

    def set_schema(self, schema: dict[str, object]) -> None:
        self._schema = dict(schema)
        self.schema_saved = True

    def get_metadata(self) -> dict[str, object]:
        return dict(self._metadata)

    def set_metadata(self, metadata: dict[str, object]) -> None:
        self._metadata = dict(metadata)
        self.metadata_saved = True


class FakeDataset:
    def __init__(self, name: str) -> None:
        self.name = name
        self.deleted = False
        self.settings = FakeDatasetSettings(
            payload={"name": name, "params": {"type": "filesystem"}},
            schema={"columns": []},
            metadata={"description": "test dataset"},
        )
        self.build_calls: list[tuple[bool, bool, list[str] | None]] = []

    def get_settings(self) -> FakeDatasetSettings:
        return self.settings

    def build(
        self,
        job_type: str = "NON_RECURSIVE_FORCED_BUILD",
        partitions: list[str] | None = None,
        wait: bool = True,
        no_fail: bool = False,
    ) -> "FakeDatasetRun":
        self.build_calls.append((wait, no_fail, list(partitions or [])))
        return FakeDatasetRun(name=self.name, job_type=job_type, partitions=partitions, wait=wait, no_fail=no_fail)

    def delete(self, drop_data: bool = False) -> dict[str, bool | str]:
        self.deleted = True
        return {"deleted": True, "name": self.name, "drop_data": drop_data}


class FakeDatasetRun:
    def __init__(
        self,
        *,
        name: str,
        job_type: str,
        partitions: list[str] | None,
        wait: bool,
        no_fail: bool,
    ) -> None:
        self.name = name
        self.job_type = job_type
        self.partitions = partitions
        self.wait = wait
        self.no_fail = no_fail
        self.raw = {"name": name, "job_type": job_type, "partitions": partitions, "wait": wait, "no_fail": no_fail}

    def get_info(self) -> dict[str, object]:
        return dict(self.raw)


class FakeDatasetCreator:
    def __init__(self) -> None:
        self.created = False
        self.created_name: str | None = None

    def with_store_into(self, connection: str, type_option_id: str | None = None, format_option_id: str | None = None) -> "FakeDatasetCreator":
        return self

    def with_copy_partitioning_from(self, dataset_ref: str, object_type: str = "DATASET") -> "FakeDatasetCreator":
        return self

    def create(self, *, overwrite: bool = False) -> FakeDataset:
        self.created = True
        assert self.created_name is not None
        return FakeDataset(self.created_name)


class FakeProject:
    def __init__(self, *, include_shared: bool = False, tags: list[str] | None = None) -> None:
        self.project_key = "DSS_DEV"
        self.datasets = {
            "customers": FakeDataset("customers"),
            "sales": FakeDataset("sales"),
        }
        self.include_shared = include_shared
        self.tags = tags
        self.created: list[tuple[str, str]] = []
        self.managed_created: list[str] = []

        def new_managed_dataset(name: str) -> FakeDatasetCreator:
            creator = FakeDatasetCreator()
            creator.created_name = name
            return creator

        self.new_managed_dataset = new_managed_dataset

    def list_datasets(self, as_type: str = "listitems", include_shared: bool = False, tags: list[str] | None = None):
        if as_type not in {"listitems", "objects"}:
            raise TypeError("unsupported as_type")
        if as_type == "objects":
            return list(self.datasets.values())
        return [FakeDatasetListItem(name) for name in self.datasets]

    def get_dataset(self, name: str) -> FakeDataset:
        return self.datasets[name]

    def create_dataset(self, name: str, type: str, params=None, formatType=None, formatParams=None) -> FakeDataset:
        self.created.append((name, type))
        self.datasets[name] = FakeDataset(name)
        return self.datasets[name]

    def create_upload_dataset(self, name: str, connection: str | None = None) -> FakeDataset:
        self.created.append((name, "upload"))
        self.datasets[name] = FakeDataset(name)
        return self.datasets[name]

    def create_filesystem_dataset(self, name: str, connection: str, path_in_connection: str) -> FakeDataset:
        self.created.append((name, "filesystem"))
        self.datasets[name] = FakeDataset(name)
        return self.datasets[name]


class DatasetsServiceTests(unittest.TestCase):
    def test_list_rejects_invalid_as_type(self) -> None:
        project = FakeProject()
        service = DatasetsService(project)
        with self.assertRaises(ValidationError):
            service.list(as_type="bad")  # type: ignore[arg-type]

    def test_list_returns_normalized_items(self) -> None:
        project = FakeProject()
        service = DatasetsService(project)
        result = service.list()
        self.assertEqual(result["project_key"], "DSS_DEV")
        self.assertEqual(result["datasets"][0]["name"], "customers")

    def test_list_objects_uses_objects(self) -> None:
        project = FakeProject()
        service = DatasetsService(project)
        result = service.list(as_type="objects")
        self.assertEqual(result["as_type"], "objects")
        self.assertEqual(result["datasets"][1]["name"], "sales")

    def test_list_preserves_dataset_type_from_api_listitem(self) -> None:
        class TypeProject(FakeProject):
            def list_datasets(self, as_type: str = "listitems", include_shared: bool = False, tags: list[str] | None = None):
                if as_type != "listitems":
                    return super().list_datasets(as_type=as_type, include_shared=include_shared, tags=tags)
                return [
                    {"id": "customers", "name": "customers", "projectKey": "DSS_DEV", "type": "CUSTOMER"},
                    {"id": "sales", "name": "sales", "projectKey": "DSS_DEV", "type": "SALES"},
                ]

        project = TypeProject()
        service = DatasetsService(project)
        result = service.list()
        self.assertEqual(result["datasets"][0]["type"], "CUSTOMER")
        self.assertEqual(result["datasets"][1]["type"], "SALES")

    def test_get_returns_settings_schema_metadata(self) -> None:
        project = FakeProject()
        service = DatasetsService(project)
        result = service.get("customers")
        self.assertEqual(result["dataset"], "customers")
        self.assertIn("settings", result)
        self.assertIn("schema", result)
        self.assertIn("metadata", result)

    def test_get_settings_returns_payload(self) -> None:
        project = FakeProject()
        service = DatasetsService(project)
        result = service.get_settings("sales")
        self.assertEqual(result["dataset"], "sales")
        self.assertEqual(result["settings"]["name"], "sales")

    def test_patch_settings_dry_run_does_not_save(self) -> None:
        project = FakeProject()
        service = DatasetsService(project)
        result = service.patch_settings("customers", {"params": {"compression": "snappy"}}, dry_run=True)
        dataset = project.datasets["customers"]
        self.assertTrue(result["dry_run"])
        self.assertFalse(dataset.settings.saved)

    def test_patch_settings_applies_and_saves(self) -> None:
        project = FakeProject()
        service = DatasetsService(project)
        result = service.patch_settings("customers", {"params": {"compression": "snappy"}}, dry_run=False)
        dataset = project.datasets["customers"]
        self.assertTrue(result["applied"])
        self.assertTrue(dataset.settings.saved)
        self.assertEqual(dataset.settings.get_raw()["params"]["compression"], "snappy")

    def test_schema_patch_respects_apply_flag(self) -> None:
        project = FakeProject()
        service = DatasetsService(project)
        dataset = project.datasets["customers"]
        result = service.set_schema("customers", {"columns": ["id"]}, dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertFalse(dataset.settings.schema_saved)

        result = service.set_schema("customers", {"columns": ["id"]}, dry_run=False)
        self.assertTrue(result["applied"])
        self.assertTrue(dataset.settings.schema_saved)

    def test_metadata_set_applies(self) -> None:
        project = FakeProject()
        service = DatasetsService(project)
        result = service.set_metadata("customers", {"owner": "ml"}, dry_run=False)
        self.assertTrue(result["applied"])
        self.assertEqual(project.datasets["customers"].settings.get_metadata()["owner"], "ml")

    def test_build_forwards_runtime_flags(self) -> None:
        project = FakeProject()
        service = DatasetsService(project)
        result = service.build(
            "sales",
            job_type="FULL_RECURSIVE_BUILD",
            partitions=["p1"],
            wait=False,
            no_fail=True,
            dry_run=False,
        )
        self.assertEqual(result["job_type"], "FULL_RECURSIVE_BUILD")
        self.assertEqual(result["partitions"], ["p1"])
        self.assertFalse(project.datasets["sales"].build_calls[-1][0])
        self.assertTrue(project.datasets["sales"].build_calls[-1][1])

    def test_delete_dry_run(self) -> None:
        project = FakeProject()
        service = DatasetsService(project)
        result = service.delete("sales", dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertFalse(project.datasets["sales"].deleted)

    def test_delete_applies(self) -> None:
        project = FakeProject()
        service = DatasetsService(project)
        result = service.delete("sales", drop_data=True, dry_run=False)
        self.assertTrue(result["applied"])
        self.assertTrue(project.datasets["sales"].deleted)

    def test_create_dry_run_and_apply(self) -> None:
        project = FakeProject()
        service = DatasetsService(project)
        result = service.create("new_dataset", dataset_type="filesystem", params={"connection": "FS"}, dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertFalse(project.datasets.get("new_dataset"))

        result = service.create("new_dataset", dataset_type="filesystem", params={"connection": "FS"}, dry_run=False)
        self.assertTrue(result["applied"])
        self.assertIsNotNone(project.datasets.get("new_dataset"))
