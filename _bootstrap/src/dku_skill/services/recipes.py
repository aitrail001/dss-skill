"""Python recipe operations."""

from __future__ import annotations

from typing import Any

from ..diffing import unified_text_diff
from ..errors import ValidationError


class RecipesService:
    """Create, inspect, update, and run Python recipes."""

    def __init__(self, project: Any) -> None:
        self.project = project

    def list(self) -> dict[str, Any]:
        recipes = self.project.list_recipes()
        return {
            "project_key": self.project.project_key,
            "recipes": [
                {
                    "name": getattr(item, "name", None),
                    "type": getattr(item, "type", None),
                }
                for item in recipes
            ],
        }

    def create_python(
        self,
        *,
        name: str,
        inputs: list[str],
        output_dataset: str,
        connection: str,
        script: str,
        dry_run: bool = True,
        overwrite_output: bool = False,
        overwrite_existing: bool = False,
    ) -> dict[str, Any]:
        existing = {getattr(item, "name", item) for item in self.project.list_recipes()}
        already_exists = name in existing
        preview = {
            "project_key": self.project.project_key,
            "recipe_name": name,
            "inputs": inputs,
            "output_dataset": output_dataset,
            "connection": connection,
            "script_preview": script[:200],
            "exists_already": already_exists,
            "overwrite_existing": overwrite_existing,
            "dry_run": dry_run,
        }
        if already_exists and not overwrite_existing:
            if dry_run:
                preview["note"] = "Recipe already exists. Use recipe write to modify it."
                return preview
            raise ValidationError(f"Recipe '{name}' already exists. Use write to modify it.")
        if already_exists:
            if dry_run:
                preview["note"] = (
                    "Recipe exists. overwrite-existing=true will replace its payload with the supplied script."
                )
                return preview
            existing_recipe = self.project.get_recipe(name)
            settings = existing_recipe.get_settings()
            before = settings.get_payload()
            changed = before != script
            if not changed:
                preview["changed"] = False
                preview["applied"] = True
                preview["message"] = "No change needed."
                return preview
            settings.set_payload(script)
            settings.save()
            return {**preview, "changed": True, "applied": True, "recipe_name": existing_recipe.name}
        if dry_run:
            return preview

        builder = self.project.new_recipe("python", name=name)
        for input_name in inputs:
            builder.with_input(input_name)
        builder.with_new_output_dataset(
            output_dataset,
            connection=connection,
            overwrite=overwrite_output,
        )
        builder.with_script(script)
        recipe = builder.create()
        return {**preview, "applied": True, "recipe_name": recipe.name}

    def read(self, recipe_name: str) -> dict[str, Any]:
        recipe = self.project.get_recipe(recipe_name)
        settings = recipe.get_settings()
        payload = settings.get_payload()
        raw = settings.get_raw() if hasattr(settings, "get_raw") else None
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "payload": payload,
            "settings": raw,
        }

    def write(self, recipe_name: str, payload: str, *, dry_run: bool = True) -> dict[str, Any]:
        recipe = self.project.get_recipe(recipe_name)
        settings = recipe.get_settings()
        before = settings.get_payload()
        diff = unified_text_diff(
            before,
            payload,
            fromfile=f"{recipe_name}:remote",
            tofile=f"{recipe_name}:local",
        )
        changed = before != payload
        result = {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "changed": changed,
            "dry_run": dry_run,
            "diff": diff,
        }
        if dry_run or not changed:
            return result

        settings.set_payload(payload)
        settings.save()
        result["applied"] = True
        return result

    def status(self, recipe_name: str) -> dict[str, Any]:
        recipe = self.project.get_recipe(recipe_name)
        status = recipe.get_status()
        if hasattr(status, "get_raw"):
            status = status.get_raw()
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "status": status,
        }

    def run(
        self,
        recipe_name: str,
        *,
        wait: bool = True,
        no_fail: bool = False,
    ) -> dict[str, Any]:
        recipe = self.project.get_recipe(recipe_name)
        job = recipe.run(wait=wait, no_fail=no_fail)
        status = job.get_status() if hasattr(job, "get_status") else None
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "job_id": getattr(job, "id", None),
            "status": status,
        }
