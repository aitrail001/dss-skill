"""Flow-related helpers (datasets/recipes runtime metadata)."""

from __future__ import annotations

from typing import Any, Literal

from ..errors import ValidationError


class FlowService:
    """Utility methods for flow-facing read operations."""

    def __init__(self, project: Any) -> None:
        self.project = project

    def list_dataset_partitions(self, dataset_name: str) -> dict[str, Any]:
        if not dataset_name:
            raise ValidationError("dataset_name is required.")
        dataset = self.project.get_dataset(dataset_name)
        if not hasattr(dataset, "get_partitions"):
            raise ValidationError(f"Dataset '{dataset_name}' does not expose get_partitions().")
        return {
            "project_key": self.project.project_key,
            "dataset": dataset_name,
            "partitions": list(dataset.get_partitions()),
        }

    def clear_partition(self, dataset_name: str, partition: str, *, dry_run: bool = True) -> dict[str, Any]:
        if not dataset_name:
            raise ValidationError("dataset_name is required.")
        if not partition:
            raise ValidationError("partition is required.")
        if not hasattr(self.project, "delete_dataset_partition"):
            raise ValidationError("Connected DSS client does not expose delete_dataset_partition().")
        if dry_run:
            return {
                "project_key": self.project.project_key,
                "dataset": dataset_name,
                "partition": partition,
                "dry_run": True,
                "changed": True,
            }
        self.project.delete_dataset_partition(dataset_name, partition)
        return {
            "project_key": self.project.project_key,
            "dataset": dataset_name,
            "partition": partition,
            "dry_run": False,
            "changed": True,
            "applied": True,
        }

    def list_datasets_links(self, dataset_name: str, *, as_type: Literal["listitems", "objects"] = "listitems") -> dict[str, Any]:
        if as_type not in {"listitems", "objects"}:
            raise ValidationError("as_type must be either 'listitems' or 'objects'.")
        if not hasattr(self.project, "get_dataset"):
            raise ValidationError("Connected project does not expose get_dataset().")
        dataset = self.project.get_dataset(dataset_name)
        if not hasattr(dataset, "get_outbound_connections"):
            raise ValidationError(f"Dataset '{dataset_name}' does not expose get_outbound_connections().")
        links = dataset.get_outbound_connections()
        if as_type == "objects":
            return {"project_key": self.project.project_key, "as_type": "objects", "dataset": dataset_name, "links": list(links)}
        return {"project_key": self.project.project_key, "as_type": "listitems", "dataset": dataset_name, "links": list(links)}
