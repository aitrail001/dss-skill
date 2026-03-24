"""Dataset operations."""

from __future__ import annotations

from typing import Any, Literal, Mapping

from ..diffing import json_diff
from ..patching import deep_merge
from ..errors import ValidationError


class DatasetsService:
    """Create, inspect, and mutate DSS datasets through documented APIs."""

    def __init__(self, project: Any) -> None:
        self.project = project

    def list(
        self,
        *,
        as_type: Literal["listitems", "objects"] = "listitems",
        include_shared: bool = False,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        if as_type not in {"listitems", "objects"}:
            raise ValidationError("as_type must be either 'listitems' or 'objects'.")

        try:
            datasets = self.project.list_datasets(
                as_type=as_type,
                include_shared=include_shared,
                tags=tags,
            )
        except TypeError:
            if as_type != "listitems":
                raise ValidationError("The connected DSS client does not support list_datasets(as_type=...).")
            datasets = self.project.list_datasets()

        return {
            "project_key": self.project.project_key,
            "as_type": as_type,
            "include_shared": include_shared,
            "tags": tags,
            "datasets": [
                self._normalize_dataset_entry(item, as_type=as_type)
                for item in datasets
            ],
        }

    def get(self, dataset_name: str) -> dict[str, Any]:
        dataset = self.project.get_dataset(dataset_name)
        settings_obj = dataset.get_settings()
        return {
            "project_key": self.project.project_key,
            "dataset": dataset_name,
            "settings": settings_obj.get_raw() if hasattr(settings_obj, "get_raw") else None,
            "schema": settings_obj.get_schema() if hasattr(settings_obj, "get_schema") else None,
            "metadata": settings_obj.get_metadata() if hasattr(settings_obj, "get_metadata") else None,
        }

    def get_definition(self, dataset_name: str) -> dict[str, Any]:
        dataset = self.project.get_dataset(dataset_name)
        if hasattr(dataset, "get_definition"):
            definition = dataset.get_definition()
        else:
            settings_obj = dataset.get_settings()
            if not hasattr(settings_obj, "get_raw"):
                raise ValidationError(f"Dataset '{dataset_name}' does not expose get_definition() or settings.get_raw().")
            definition = settings_obj.get_raw()
        return {
            "project_key": self.project.project_key,
            "dataset": dataset_name,
            "definition": definition,
        }

    def set_definition(
        self,
        dataset_name: str,
        definition: Mapping[str, Any],
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        dataset = self.project.get_dataset(dataset_name)
        if hasattr(dataset, "get_definition") and hasattr(dataset, "set_definition"):
            before = dataset.get_definition()
            setter = getattr(dataset, "set_definition")
            saver = getattr(dataset, "save", None)
        else:
            settings_obj = dataset.get_settings()
            if not hasattr(settings_obj, "get_raw") or not hasattr(settings_obj, "set_raw"):
                raise ValidationError(f"Dataset '{dataset_name}' does not expose definition-level setters.")
            before = settings_obj.get_raw()
            setter = settings_obj.set_raw
            saver = getattr(settings_obj, "save", None)

        after = dict(deep_merge(before, definition) if isinstance(before, Mapping) else definition)
        changed = before != after
        result = {
            "project_key": self.project.project_key,
            "dataset": dataset_name,
            "changed": changed,
            "dry_run": dry_run,
            "diff": json_diff(before, after, fromfile=f"{dataset_name}:definition-remote", tofile=f"{dataset_name}:definition-local"),
        }
        if dry_run or not changed:
            return result

        setter(dict(after))
        if callable(saver):
            saver()
        result["applied"] = True
        return result

    def get_settings(self, dataset_name: str) -> dict[str, Any]:
        dataset = self.project.get_dataset(dataset_name)
        settings_obj = dataset.get_settings()
        if not hasattr(settings_obj, "get_raw"):
            raise ValidationError(f"Dataset '{dataset_name}' settings do not expose get_raw().")
        return {
            "project_key": self.project.project_key,
            "dataset": dataset_name,
            "settings": settings_obj.get_raw(),
        }

    def patch_settings(
        self,
        dataset_name: str,
        patch_data: Mapping[str, Any],
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        dataset = self.project.get_dataset(dataset_name)
        settings = dataset.get_settings()
        before = settings.get_raw()
        if not isinstance(before, Mapping):
            raise ValidationError(f"Dataset '{dataset_name}' settings are not JSON-mapping payloads.")

        after = deep_merge(before, patch_data)
        diff = json_diff(before, after, fromfile=f"{dataset_name}:remote", tofile=f"{dataset_name}:local")
        changed = before != after
        result = {
            "project_key": self.project.project_key,
            "dataset": dataset_name,
            "changed": changed,
            "dry_run": dry_run,
            "diff": diff,
        }
        if dry_run or not changed:
            return result

        settings_raw = settings.get_raw()
        if isinstance(settings_raw, dict):
            if hasattr(settings, "set_raw") and callable(settings.set_raw):
                settings.set_raw(dict(after))
            else:
                settings_raw.clear()
                settings_raw.update(after)
        settings.save()
        result["applied"] = True
        return result

    def get_schema(self, dataset_name: str) -> dict[str, Any]:
        dataset = self.project.get_dataset(dataset_name)
        settings = dataset.get_settings()
        if not hasattr(settings, "get_schema"):
            raise ValidationError(f"Dataset '{dataset_name}' does not expose schema methods.")
        return {
            "project_key": self.project.project_key,
            "dataset": dataset_name,
            "schema": settings.get_schema(),
        }

    def set_schema(
        self,
        dataset_name: str,
        schema: Mapping[str, Any],
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        dataset = self.project.get_dataset(dataset_name)
        settings = dataset.get_settings()
        if not hasattr(settings, "get_schema") or not hasattr(settings, "set_schema"):
            raise ValidationError(f"Dataset '{dataset_name}' does not expose schema methods.")

        before = settings.get_schema()
        changed = before != schema
        diff = json_diff(before, schema, fromfile=f"{dataset_name}:schema-remote", tofile=f"{dataset_name}:schema-local")
        result = {
            "project_key": self.project.project_key,
            "dataset": dataset_name,
            "changed": changed,
            "dry_run": dry_run,
            "diff": diff,
        }
        if dry_run or not changed:
            return result

        settings.set_schema(dict(schema))
        result["applied"] = True
        return result

    def get_metadata(self, dataset_name: str) -> dict[str, Any]:
        dataset = self.project.get_dataset(dataset_name)
        settings = dataset.get_settings()
        if not hasattr(settings, "get_metadata"):
            raise ValidationError(f"Dataset '{dataset_name}' does not expose metadata methods.")
        return {
            "project_key": self.project.project_key,
            "dataset": dataset_name,
            "metadata": settings.get_metadata(),
        }

    def set_metadata(
        self,
        dataset_name: str,
        metadata: Mapping[str, Any],
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        dataset = self.project.get_dataset(dataset_name)
        settings = dataset.get_settings()
        if not hasattr(settings, "get_metadata") or not hasattr(settings, "set_metadata"):
            raise ValidationError(f"Dataset '{dataset_name}' does not expose metadata methods.")

        before = settings.get_metadata()
        after = deep_merge(before, metadata)
        changed = before != after
        diff = json_diff(before, after, fromfile=f"{dataset_name}:metadata-remote", tofile=f"{dataset_name}:metadata-local")
        result = {
            "project_key": self.project.project_key,
            "dataset": dataset_name,
            "changed": changed,
            "dry_run": dry_run,
            "diff": diff,
        }
        if dry_run or not changed:
            return result

        settings.set_metadata(dict(after))
        result["applied"] = True
        return result

    def build(
        self,
        dataset_name: str,
        *,
        job_type: str = "NON_RECURSIVE_FORCED_BUILD",
        partitions: list[str] | None = None,
        wait: bool = True,
        no_fail: bool = False,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        if dry_run:
            return {
                "project_key": self.project.project_key,
                "dataset": dataset_name,
                "job_type": job_type,
                "partitions": partitions,
                "wait": wait,
                "no_fail": no_fail,
                "dry_run": True,
            }

        dataset = self.project.get_dataset(dataset_name)
        run = dataset.build(job_type=job_type, partitions=partitions, wait=wait, no_fail=no_fail)
        info = run.get_info() if hasattr(run, "get_info") else {"dataset": dataset_name, "job_type": job_type}
        return {
            "project_key": self.project.project_key,
            "dataset": dataset_name,
            "job_type": job_type,
            "partitions": partitions,
            "wait": wait,
            "no_fail": no_fail,
            "dry_run": False,
            "run": info,
        }

    def create(
        self,
        name: str,
        *,
        dataset_type: str,
        params: Mapping[str, Any] | None = None,
        format_type: str | None = None,
        format_params: Mapping[str, Any] | None = None,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        params_dict = dict(params or {})
        result = {
            "project_key": self.project.project_key,
            "dataset": name,
            "dataset_type": dataset_type,
            "dry_run": dry_run,
        }
        if dry_run:
            return result

        if not hasattr(self.project, "create_dataset"):
            raise ValidationError("The connected DSS client does not expose create_dataset().")
        dataset = self.project.create_dataset(
            name=name,
            type=dataset_type,
            params=dict(params_dict) or None,
            formatType=format_type,
            formatParams=dict(format_params or {}),
        )
        return {
            **result,
            "applied": True,
            "created_dataset": getattr(dataset, "name", name),
        }

    def create_upload_dataset(self, name: str, connection: str | None = None, *, dry_run: bool = True) -> dict[str, Any]:
        result = {
            "project_key": self.project.project_key,
            "dataset": name,
            "connection": connection,
            "dry_run": dry_run,
            "create_method": "upload",
        }
        if dry_run:
            return result
        if not hasattr(self.project, "create_upload_dataset"):
            raise ValidationError("The connected DSS client does not expose create_upload_dataset().")
        dataset = self.project.create_upload_dataset(name, connection=connection)
        return {**result, "applied": True, "created_dataset": getattr(dataset, "name", name)}

    def create_filesystem_dataset(
        self,
        name: str,
        *,
        connection: str,
        path_in_connection: str,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        result = {
            "project_key": self.project.project_key,
            "dataset": name,
            "connection": connection,
            "path_in_connection": path_in_connection,
            "dry_run": dry_run,
            "create_method": "filesystem",
        }
        if dry_run:
            return result
        if not hasattr(self.project, "create_filesystem_dataset"):
            raise ValidationError("The connected DSS client does not expose create_filesystem_dataset().")
        dataset = self.project.create_filesystem_dataset(name, connection=connection, path_in_connection=path_in_connection)
        return {**result, "applied": True, "created_dataset": getattr(dataset, "name", name)}

    def create_managed(
        self,
        name: str,
        *,
        connection: str,
        type_option_id: str | None = None,
        format_option_id: str | None = None,
        copy_partitioning_from: str | None = None,
        overwrite: bool = False,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        result = {
            "project_key": self.project.project_key,
            "dataset": name,
            "connection": connection,
            "type_option_id": type_option_id,
            "format_option_id": format_option_id,
            "copy_partitioning_from": copy_partitioning_from,
            "overwrite": overwrite,
            "dry_run": dry_run,
            "create_method": "managed",
        }
        if dry_run:
            return result

        if not hasattr(self.project, "new_managed_dataset"):
            raise ValidationError("The connected DSS client does not expose new_managed_dataset().")
        builder = self.project.new_managed_dataset(name)
        with_store_into = getattr(builder, "with_store_into")
        with_copy_partitioning_from = getattr(builder, "with_copy_partitioning_from", None)
        with_store_into(connection=connection, type_option_id=type_option_id, format_option_id=format_option_id)
        if copy_partitioning_from and callable(with_copy_partitioning_from):
            with_copy_partitioning_from(dataset_ref=copy_partitioning_from, object_type="DATASET")
        dataset = builder.create(overwrite=overwrite)
        return {**result, "applied": True, "created_dataset": getattr(dataset, "name", name)}

    def delete(self, dataset_name: str, *, drop_data: bool = False, dry_run: bool = True) -> dict[str, Any]:
        result = {
            "project_key": self.project.project_key,
            "dataset": dataset_name,
            "drop_data": drop_data,
            "dry_run": dry_run,
        }
        if dry_run:
            return result

        dataset = self.project.get_dataset(dataset_name)
        if not hasattr(dataset, "delete"):
            raise ValidationError(f"Dataset '{dataset_name}' does not expose delete().")
        result["delete_result"] = dataset.delete(drop_data=drop_data)
        result["applied"] = True
        return result

    def copy_to(
        self,
        dataset_name: str,
        target: str,
        *,
        sync_schema: bool = True,
        write_mode: str = "OVERWRITE",
        dry_run: bool = True,
    ) -> dict[str, Any]:
        result = {
            "project_key": self.project.project_key,
            "dataset": dataset_name,
            "target": target,
            "sync_schema": sync_schema,
            "write_mode": write_mode,
            "dry_run": dry_run,
            "changed": True,
        }
        if dry_run:
            return result
        dataset = self.project.get_dataset(dataset_name)
        if not hasattr(dataset, "copy_to"):
            raise ValidationError(f"Dataset '{dataset_name}' does not expose copy_to().")
        result["result"] = dataset.copy_to(target=target, sync_schema=sync_schema, write_mode=write_mode)
        result["applied"] = True
        return result

    def clear(self, dataset_name: str, *, partitions: list[str] | None = None, dry_run: bool = True) -> dict[str, Any]:
        result = {
            "project_key": self.project.project_key,
            "dataset": dataset_name,
            "partitions": partitions,
            "dry_run": dry_run,
            "changed": True,
        }
        if dry_run:
            return result
        dataset = self.project.get_dataset(dataset_name)
        if not hasattr(dataset, "clear"):
            raise ValidationError(f"Dataset '{dataset_name}' does not expose clear().")
        result["result"] = dataset.clear(partitions=partitions)
        result["applied"] = True
        return result

    def uploaded_add_file(
        self,
        dataset_name: str,
        fp: Any,
        filename: str,
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        result = {
            "project_key": self.project.project_key,
            "dataset": dataset_name,
            "filename": filename,
            "dry_run": dry_run,
        }
        if dry_run:
            return {**result, "changed": True}
        dataset = self.project.get_dataset(dataset_name)
        if not hasattr(dataset, "uploaded_add_file"):
            raise ValidationError(f"Dataset '{dataset_name}' does not expose uploaded_add_file().")
        result["result"] = dataset.uploaded_add_file(fp=fp, filename=filename)
        result["applied"] = True
        result["changed"] = True
        return result

    def create_fslike_dataset(
        self,
        name: str,
        *,
        dataset_type: str,
        connection: str,
        path_in_connection: str,
        extra_params: Mapping[str, Any] | None = None,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        result = {
            "project_key": self.project.project_key,
            "dataset": name,
            "dataset_type": dataset_type,
            "connection": connection,
            "path_in_connection": path_in_connection,
            "dry_run": dry_run,
            "create_method": "fslike",
        }
        if dry_run:
            return result
        if not hasattr(self.project, "create_fslike_dataset"):
            raise ValidationError("The connected DSS client does not expose create_fslike_dataset().")
        dataset = self.project.create_fslike_dataset(
            name=name,
            dataset_type=dataset_type,
            connection=connection,
            path_in_connection=path_in_connection,
            extra_params=dict(extra_params or {}),
        )
        return {**result, "applied": True, "created_dataset": getattr(dataset, "name", name)}

    def create_sql_table_dataset(
        self,
        name: str,
        *,
        dataset_type: str,
        connection: str,
        table: str,
        schema: str,
        catalog: str | None = None,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        result = {
            "project_key": self.project.project_key,
            "dataset": name,
            "dataset_type": dataset_type,
            "connection": connection,
            "table": table,
            "schema": schema,
            "catalog": catalog,
            "dry_run": dry_run,
            "create_method": "sql_table",
        }
        if dry_run:
            return result
        if not hasattr(self.project, "create_sql_table_dataset"):
            raise ValidationError("The connected DSS client does not expose create_sql_table_dataset().")
        dataset = self.project.create_sql_table_dataset(
            name,
            dataset_type,
            connection,
            table,
            schema,
            catalog,
        )
        return {**result, "applied": True, "created_dataset": getattr(dataset, "name", name)}

    def create_s3_dataset(
        self,
        name: str,
        *,
        connection: str,
        path_in_connection: str,
        bucket: str | None = None,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        result = {
            "project_key": self.project.project_key,
            "dataset": name,
            "connection": connection,
            "path_in_connection": path_in_connection,
            "bucket": bucket,
            "dry_run": dry_run,
            "create_method": "s3",
        }
        if dry_run:
            return result
        if not hasattr(self.project, "create_s3_dataset"):
            raise ValidationError("The connected DSS client does not expose create_s3_dataset().")
        dataset = self.project.create_s3_dataset(name, connection, path_in_connection, bucket=bucket)
        return {**result, "applied": True, "created_dataset": getattr(dataset, "name", name)}

    def create_gcs_dataset(
        self,
        name: str,
        *,
        connection: str,
        path_in_connection: str,
        bucket: str | None = None,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        result = {
            "project_key": self.project.project_key,
            "dataset": name,
            "connection": connection,
            "path_in_connection": path_in_connection,
            "bucket": bucket,
            "dry_run": dry_run,
            "create_method": "gcs",
        }
        if dry_run:
            return result
        if not hasattr(self.project, "create_gcs_dataset"):
            raise ValidationError("The connected DSS client does not expose create_gcs_dataset().")
        dataset = self.project.create_gcs_dataset(name, connection, path_in_connection, bucket=bucket)
        return {**result, "applied": True, "created_dataset": getattr(dataset, "name", name)}

    def create_azure_blob_dataset(
        self,
        name: str,
        *,
        connection: str,
        path_in_connection: str,
        container: str | None = None,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        result = {
            "project_key": self.project.project_key,
            "dataset": name,
            "connection": connection,
            "path_in_connection": path_in_connection,
            "container": container,
            "dry_run": dry_run,
            "create_method": "azure_blob",
        }
        if dry_run:
            return result
        if not hasattr(self.project, "create_azure_blob_dataset"):
            raise ValidationError("The connected DSS client does not expose create_azure_blob_dataset().")
        dataset = self.project.create_azure_blob_dataset(name, connection, path_in_connection, container=container)
        return {**result, "applied": True, "created_dataset": getattr(dataset, "name", name)}

    def _normalize_dataset_entry(self, item: object, *, as_type: Literal["listitems", "objects"]) -> dict[str, Any]:
        if isinstance(item, dict):
            dataset_type = item.get("type") or item.get("kind") or item.get("datasetType") or "dataset"
            return {
                "id": str(item.get("id") or item.get("name") or "") ,
                "name": item.get("name") or item.get("id"),
                "project_key": item.get("projectKey") or item.get("project_key") or self.project.project_key,
                "type": dataset_type,
            }

        dataset_obj = item
        if as_type == "objects" and hasattr(dataset_obj, "to_dataset"):
            try:
                dataset_obj = dataset_obj.to_dataset()
            except Exception:
                dataset_obj = item

        return {
            "id": _dataset_id(dataset_obj),
            "name": _dataset_name(dataset_obj),
            "project_key": _dataset_attr(dataset_obj, "project_key") or self.project.project_key,
            "type": _dataset_attr(dataset_obj, "type") or _dataset_attr(dataset_obj, "kind"),
        }


def _dataset_attr(item: object, name: str) -> str | None:
    if isinstance(item, dict):
        value = item.get(name)
        return str(value) if value is not None else None
    value = getattr(item, name, None)
    return str(value) if value is not None else None


def _dataset_id(item: object) -> str:
    return (
        _dataset_attr(item, "id")
        or _dataset_attr(item, "name")
        or _dataset_attr(item, "dataset")
        or ""
    )


def _dataset_name(item: object) -> str | None:
    return (
        _dataset_attr(item, "name")
        or _dataset_attr(item, "id")
        or _dataset_attr(item, "dataset")
    )
