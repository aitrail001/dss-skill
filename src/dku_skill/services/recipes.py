"""Python recipe operations."""

from __future__ import annotations

from typing import Any, Literal, Mapping

from ..diffing import unified_text_diff
from ..patching import deep_merge
from ..errors import ValidationError
from ..diffing import changed
from ..diffing import json_diff


class RecipesService:
    """Create, inspect, update, and run Python recipes."""

    def __init__(self, project: Any) -> None:
        self.project = project

    def list(self, *, as_type: Literal["listitems", "objects"] = "listitems") -> dict[str, Any]:
        if as_type not in {"listitems", "objects"}:
            raise ValidationError("as_type must be either 'listitems' or 'objects'.")
        try:
            recipes = self.project.list_recipes(as_type=as_type)
        except TypeError:
            if as_type != "listitems":
                raise ValidationError("The connected DSS client does not support list_recipes(as_type=...).")
            recipes = self.project.list_recipes()
        return {
            "project_key": self.project.project_key,
            "as_type": as_type,
            "recipes": [
                self._normalize_recipe(item, as_type=as_type, fallback_project_key=self.project.project_key)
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

    def delete(self, recipe_name: str, *, dry_run: bool = True) -> dict[str, Any]:
        existing = {self._recipe_name(item) for item in self.project.list_recipes()}
        exists = recipe_name in existing
        result = {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "exists": exists,
            "dry_run": dry_run,
        }
        if not exists:
            raise ValidationError(f"Recipe '{recipe_name}' does not exist.")
        if dry_run:
            result["changed"] = True
            return result

        recipe = self.project.get_recipe(recipe_name)
        recipe.delete()
        result["changed"] = True
        result["applied"] = True
        return result

    def get_settings(self, recipe_name: str) -> dict[str, Any]:
        recipe = self.project.get_recipe(recipe_name)
        settings = recipe.get_settings()
        payload = settings.get_payload() if hasattr(settings, "get_payload") else None
        raw = settings.get_raw() if hasattr(settings, "get_raw") else None
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "payload": payload,
            "settings": raw,
        }

    def patch_settings(
        self,
        recipe_name: str,
        patch_data: Mapping[str, Any],
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        recipe = self.project.get_recipe(recipe_name)
        settings = recipe.get_settings()
        if not hasattr(settings, "get_raw"):
            raise ValidationError(f"Recipe '{recipe_name}' settings do not expose raw settings JSON.")

        before = settings.get_raw()
        if not isinstance(before, Mapping):
            raise ValidationError(f"Recipe '{recipe_name}' settings raw payload must be a mapping.")

        after = deep_merge(before, patch_data)
        diff = json_diff(before, after, fromfile=f"{recipe_name}:remote", tofile=f"{recipe_name}:local")
        is_changed = changed(before, after)
        result = {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "changed": is_changed,
            "dry_run": dry_run,
            "diff": diff,
        }
        if dry_run or not is_changed:
            return result

        updated = settings.get_raw()
        if isinstance(updated, dict):
            updated.clear()
            updated.update(after)
        else:  # pragma: no cover - defensive fallback for un-modeled settings
            raise ValidationError(f"Recipe '{recipe_name}' settings raw payload is not writable.")
        if "payload" in after and hasattr(settings, "set_payload"):
            payload_value = after["payload"]
            if isinstance(payload_value, str):
                settings.set_payload(payload_value)
        settings.save()
        result["applied"] = True
        return result

    def has_input(self, recipe_name: str, dataset: str) -> bool:
        recipe = self.project.get_recipe(recipe_name)
        settings = recipe.get_settings()
        if not hasattr(settings, "has_input"):
            raise ValidationError(f"Recipe '{recipe_name}' settings do not expose has_input().")
        return bool(settings.has_input(dataset))

    def replace_input(
        self,
        recipe_name: str,
        *,
        old_input: str,
        new_input: str,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        recipe = self.project.get_recipe(recipe_name)
        settings = recipe.get_settings()
        if not hasattr(settings, "replace_input"):
            raise ValidationError(f"Recipe '{recipe_name}' settings do not expose replace_input().")

        before = self.has_input(recipe_name, old_input)
        if not before:
            raise ValidationError(
                f"Input '{old_input}' was not found in recipe '{recipe_name}'."
            )

        result = {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "old_input": old_input,
            "new_input": new_input,
            "changed": old_input != new_input,
            "dry_run": dry_run,
        }
        if dry_run or not result["changed"]:
            return result

        settings.replace_input(old_input, new_input)
        settings.save()
        result["applied"] = True
        return result

    def set_code_env(
        self,
        recipe_name: str,
        *,
        inherit: bool | None = None,
        code_env: str | None = None,
        use_builtin: bool | None = None,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        options = [bool(inherit is not None), code_env is not None, use_builtin is True]
        if sum(1 for option in options if option) != 1:
            raise ValidationError(
                "set-code-env requires exactly one of --inherit, --code-env, or --use-builtin."
            )
        recipe = self.project.get_recipe(recipe_name)
        settings = recipe.get_settings()
        if not hasattr(settings, "set_code_env"):
            raise ValidationError(f"Recipe '{recipe_name}' settings do not expose set_code_env().")

        before = settings.get_raw() if hasattr(settings, "get_raw") else None
        result = {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "inherit": inherit,
            "code_env": code_env,
            "dry_run": dry_run,
            "changed": True,
        }
        if dry_run:
            return result

        kwargs: dict[str, Any] = {}
        if inherit is not None:
            kwargs["inherit"] = inherit
        if code_env is not None:
            kwargs["code_env"] = code_env
        if use_builtin is True:
            kwargs["use_builtin"] = True
        settings.set_code_env(**kwargs)
        settings.save()
        result["applied"] = True
        if isinstance(before, Mapping):
            after = settings.get_raw()
            if isinstance(after, Mapping):
                result["changed"] = before != after
        return result

    def rename(
        self,
        recipe_name: str,
        *,
        new_name: str,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        recipe = self.project.get_recipe(recipe_name)
        if not hasattr(recipe, "rename"):
            raise ValidationError(f"Recipe '{recipe_name}' does not expose rename().")
        changed = recipe_name != new_name
        result = {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "new_name": new_name,
            "changed": changed,
            "dry_run": dry_run,
        }
        if dry_run or not changed:
            return result
        recipe.rename(new_name)
        result["applied"] = True
        return result

    def metadata(self, recipe_name: str) -> dict[str, Any]:
        recipe = self.project.get_recipe(recipe_name)
        if not hasattr(recipe, "get_metadata"):
            raise ValidationError(f"Recipe '{recipe_name}' does not expose get_metadata().")
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "metadata": recipe.get_metadata(),
        }

    def set_metadata(
        self,
        recipe_name: str,
        metadata: Mapping[str, Any],
        *,
        dry_run: bool = True,
        merge: bool = True,
    ) -> dict[str, Any]:
        recipe = self.project.get_recipe(recipe_name)
        if not hasattr(recipe, "set_metadata"):
            raise ValidationError(f"Recipe '{recipe_name}' does not expose set_metadata().")

        before = recipe.get_metadata() if hasattr(recipe, "get_metadata") else {}
        if not isinstance(before, Mapping):
            raise ValidationError(f"Recipe '{recipe_name}' metadata must be a mapping.")
        after = deep_merge(before, metadata) if merge else dict(metadata)
        changed = before != after
        result = {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "changed": changed,
            "dry_run": dry_run,
            "metadata": after,
        }
        if dry_run or not changed:
            return result

        recipe.set_metadata(dict(after))
        if hasattr(recipe, "save") and callable(getattr(recipe, "save")):
            recipe.save()
        result["applied"] = True
        return result

    def get_payload(self, recipe_name: str) -> dict[str, Any]:
        settings = self._get_settings(recipe_name)
        if hasattr(settings, "get_payload"):
            payload: Any = settings.get_payload()
        elif hasattr(settings, "str_payload"):
            payload = getattr(settings, "str_payload")
        else:
            raise ValidationError(f"Recipe '{recipe_name}' settings do not expose get_payload().")
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "payload": payload,
        }

    def set_payload(
        self,
        recipe_name: str,
        payload: str,
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        return self.write(recipe_name, payload, dry_run=dry_run)

    def get_json_payload(self, recipe_name: str) -> dict[str, Any]:
        settings = self._get_settings(recipe_name)
        if hasattr(settings, "get_json_payload"):
            payload = settings.get_json_payload()
        elif hasattr(settings, "get_payload"):
            payload = settings.get_payload()
            if isinstance(payload, str):
                raise ValidationError(
                    f"Recipe '{recipe_name}' payload is text, not JSON. "
                    "Call get_payload() for code recipes."
                )
            payload = payload
        else:
            raise ValidationError(f"Recipe '{recipe_name}' settings do not expose get_json_payload().")
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "payload": payload,
        }

    def set_json_payload(
        self,
        recipe_name: str,
        payload: Mapping[str, Any],
        *,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        settings = self._get_settings(recipe_name)
        if not hasattr(settings, "set_json_payload"):
            raise ValidationError(f"Recipe '{recipe_name}' settings do not expose set_json_payload().")
        before = settings.get_json_payload() if hasattr(settings, "get_json_payload") else None
        changed = before != payload
        diff = json_diff(before, payload, fromfile=f"{recipe_name}:remote", tofile=f"{recipe_name}:local")
        result = {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "changed": changed,
            "dry_run": dry_run,
            "diff": diff,
        }
        if dry_run or not changed:
            return result

        settings.set_json_payload(dict(payload))
        settings.save()
        result["applied"] = True
        return result

    def get_recipe_raw_definition(self, recipe_name: str) -> dict[str, Any]:
        settings = self._get_settings(recipe_name)
        if not hasattr(settings, "get_recipe_raw_definition"):
            raise ValidationError(
                f"Recipe '{recipe_name}' settings do not expose get_recipe_raw_definition()."
            )
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "raw_definition": settings.get_recipe_raw_definition(),
        }

    def get_recipe_inputs(self, recipe_name: str) -> dict[str, Any]:
        settings = self._get_settings(recipe_name)
        if not hasattr(settings, "get_recipe_inputs"):
            raise ValidationError(f"Recipe '{recipe_name}' settings do not expose get_recipe_inputs().")
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "inputs": settings.get_recipe_inputs(),
        }

    def get_recipe_outputs(self, recipe_name: str) -> dict[str, Any]:
        settings = self._get_settings(recipe_name)
        if not hasattr(settings, "get_recipe_outputs"):
            raise ValidationError(f"Recipe '{recipe_name}' settings do not expose get_recipe_outputs().")
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "outputs": settings.get_recipe_outputs(),
        }

    def get_recipe_params(self, recipe_name: str) -> dict[str, Any]:
        settings = self._get_settings(recipe_name)
        if not hasattr(settings, "get_recipe_params"):
            raise ValidationError(f"Recipe '{recipe_name}' settings do not expose get_recipe_params().")
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "params": settings.get_recipe_params(),
        }

    def has_output(self, recipe_name: str, dataset: str) -> bool:
        settings = self._get_settings(recipe_name)
        if not hasattr(settings, "has_output"):
            raise ValidationError(f"Recipe '{recipe_name}' settings do not expose has_output().")
        return bool(settings.has_output(dataset))

    def replace_output(
        self,
        recipe_name: str,
        *,
        old_output: str,
        new_output: str,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        settings = self._get_settings(recipe_name)
        if not hasattr(settings, "replace_output"):
            raise ValidationError(f"Recipe '{recipe_name}' settings do not expose replace_output().")

        before = settings.has_output(old_output)
        if not before:
            raise ValidationError(
                f"Output '{old_output}' was not found in recipe '{recipe_name}'."
            )

        result = {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "old_output": old_output,
            "new_output": new_output,
            "changed": old_output != new_output,
            "dry_run": dry_run,
        }
        if dry_run or not result["changed"]:
            return result

        settings.replace_output(old_output, new_output)
        settings.save()
        result["applied"] = True
        return result

    def add_input(
        self,
        recipe_name: str,
        *,
        input_ref: str,
        role: str = "main",
        partition_deps: Any = None,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        settings = self._get_settings(recipe_name)
        if not hasattr(settings, "add_input"):
            raise ValidationError(f"Recipe '{recipe_name}' settings do not expose add_input().")

        result = {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "input_ref": input_ref,
            "role": role,
            "partition_deps": partition_deps,
            "dry_run": dry_run,
            "changed": True,
        }
        if dry_run:
            return result

        if partition_deps is None:
            settings.add_input(role, input_ref)
        else:
            settings.add_input(role, input_ref, partition_deps=partition_deps)
        settings.save()
        result["applied"] = True
        return result

    def add_output(
        self,
        recipe_name: str,
        *,
        output_ref: str,
        append: bool = False,
        role: str = "main",
        dry_run: bool = True,
    ) -> dict[str, Any]:
        settings = self._get_settings(recipe_name)
        if not hasattr(settings, "add_output"):
            raise ValidationError(f"Recipe '{recipe_name}' settings do not expose add_output().")

        result = {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "output_ref": output_ref,
            "append": append,
            "role": role,
            "dry_run": dry_run,
            "changed": True,
        }
        if dry_run:
            return result

        settings.add_output(output_ref, append=append, role=role)
        settings.save()
        result["applied"] = True
        return result

    def discussions(self, recipe_name: str) -> dict[str, Any]:
        recipe = self.project.get_recipe(recipe_name)
        if not hasattr(recipe, "get_discussions"):
            raise ValidationError(f"Recipe '{recipe_name}' does not expose get_discussions().")
        discussions = recipe.get_discussions()
        payload = discussions.get_raw() if hasattr(discussions, "get_raw") else discussions
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "discussions": payload,
        }

    def continuous_activity(self, recipe_name: str) -> dict[str, Any]:
        recipe = self.project.get_recipe(recipe_name)
        if not hasattr(recipe, "get_continuous_activity"):
            raise ValidationError(f"Recipe '{recipe_name}' does not expose get_continuous_activity().")
        activity = recipe.get_continuous_activity()
        payload = activity.get_raw() if hasattr(activity, "get_raw") else activity
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "continuous_activity": payload,
        }

    def move_to_zone(
        self,
        recipe_name: str,
        *,
        zone: Any,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        recipe = self.project.get_recipe(recipe_name)
        if not hasattr(recipe, "move_to_zone"):
            raise ValidationError(f"Recipe '{recipe_name}' does not expose move_to_zone().")
        result = {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "zone": zone,
            "dry_run": dry_run,
            "changed": True,
        }
        if dry_run:
            return result
        recipe.move_to_zone(zone)
        result["applied"] = True
        return result

    def get_flat_input_refs(self, recipe_name: str) -> dict[str, Any]:
        settings = self._get_settings(recipe_name)
        if not hasattr(settings, "get_flat_input_refs"):
            raise ValidationError(
                f"Recipe '{recipe_name}' settings do not expose get_flat_input_refs()."
            )
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "input_refs": settings.get_flat_input_refs(),
        }

    def get_flat_output_refs(self, recipe_name: str) -> dict[str, Any]:
        settings = self._get_settings(recipe_name)
        if not hasattr(settings, "get_flat_output_refs"):
            raise ValidationError(
                f"Recipe '{recipe_name}' settings do not expose get_flat_output_refs()."
            )
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "output_refs": settings.get_flat_output_refs(),
        }

    def schema_updates(
        self,
        recipe_name: str,
        *,
        apply_updates: bool = False,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        recipe = self.project.get_recipe(recipe_name)
        updates = recipe.compute_schema_updates()
        any_action_required = (
            updates.any_action_required() if hasattr(updates, "any_action_required") else None
        )
        raw = updates.get_raw() if hasattr(updates, "get_raw") else None
        if raw is None and hasattr(updates, "to_dict"):
            raw = updates.to_dict()
        result = {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "dry_run": dry_run,
            "any_action_required": any_action_required,
            "updates": raw,
        }
        if apply_updates and not dry_run:
            if hasattr(updates, "apply"):
                updates.apply()
                result["applied"] = True
            else:
                result["applied"] = False
                result["error"] = (
                    "The connected DSS API object does not expose apply() for schema updates."
                )
        return result

    def status(self, recipe_name: str) -> dict[str, Any]:
        recipe = self.project.get_recipe(recipe_name)
        status = recipe.get_status()
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "status": self._status_payload(status),
        }

    def status_selected_engine_details(self, recipe_name: str) -> dict[str, Any]:
        status = self._get_status(recipe_name)
        if not hasattr(status, "get_selected_engine_details"):
            raise ValidationError(f"Recipe '{recipe_name}' status does not expose get_selected_engine_details().")
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "selected_engine_details": status.get_selected_engine_details(),
        }

    def status_engines_details(self, recipe_name: str) -> dict[str, Any]:
        status = self._get_status(recipe_name)
        if not hasattr(status, "get_engines_details"):
            raise ValidationError(f"Recipe '{recipe_name}' status does not expose get_engines_details().")
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "engines_details": status.get_engines_details(),
        }

    def status_messages(self, recipe_name: str, *, as_objects: bool = False) -> dict[str, Any]:
        status = self._get_status(recipe_name)
        if not hasattr(status, "get_status_messages"):
            raise ValidationError(f"Recipe '{recipe_name}' status does not expose get_status_messages().")
        messages = status.get_status_messages(as_objects=as_objects)
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "messages": messages,
            "as_objects": as_objects,
        }

    def status_severity(self, recipe_name: str) -> dict[str, Any]:
        status = self._get_status(recipe_name)
        if not hasattr(status, "get_status_severity"):
            raise ValidationError(f"Recipe '{recipe_name}' status does not expose get_status_severity().")
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "status_severity": status.get_status_severity(),
        }

    def run(
        self,
        recipe_name: str,
        *,
        job_type: str = "NON_RECURSIVE_FORCED_BUILD",
        partitions: list[str] | None = None,
        wait: bool = True,
        no_fail: bool = False,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        recipe = self.project.get_recipe(recipe_name)
        preview = {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "changed": True,
            "dry_run": dry_run,
            "job_type": job_type,
            "partitions": partitions,
            "wait": wait,
            "no_fail": no_fail,
        }
        if dry_run:
            preview["next_step"] = "Re-run with --apply to trigger run."
            return preview

        job = recipe.run(job_type=job_type, partitions=partitions, wait=wait, no_fail=no_fail)
        job_status = job.get_status() if hasattr(job, "get_status") else None
        return {
            **preview,
            "applied": True,
            "dry_run": False,
            "job_id": getattr(job, "id", None),
            "status": job_status,
            "job_status": job_status,
        }

    def _get_status(self, recipe_name: str) -> Any:
        recipe = self.project.get_recipe(recipe_name)
        status = recipe.get_status()
        return status

    def _get_settings(self, recipe_name: str) -> Any:
        recipe = self.project.get_recipe(recipe_name)
        if not hasattr(recipe, "get_settings"):
            raise ValidationError(f"Recipe '{recipe_name}' does not expose get_settings().")
        return recipe.get_settings()

    def _status_payload(self, status: Any) -> Any:
        if hasattr(status, "get_raw"):
            raw = status.get_raw()
            if isinstance(raw, Mapping):
                return raw
        if isinstance(status, Mapping):
            return dict(status)
        return status

    @staticmethod
    def _recipe_name(item: Any) -> str:
        return str(getattr(item, "name", item))

    @staticmethod
    def _normalize_recipe(item: Any, *, as_type: str, fallback_project_key: str) -> dict[str, Any]:
        if as_type == "objects":
            to_recipe = getattr(item, "to_recipe", None)
            if callable(to_recipe):
                item = to_recipe()
        if isinstance(item, Mapping):
            return {
                "id": item.get("id"),
                "name": item.get("name"),
                "type": item.get("type"),
                "tags": item.get("tags"),
                "project_key": item.get("projectKey", item.get("project_key", fallback_project_key)),
            }
        return {
            "id": getattr(item, "id", None),
            "name": RecipesService._recipe_name(item),
            "type": getattr(item, "type", None),
            "tags": getattr(item, "tags", None),
            "project_key": getattr(item, "project_key", fallback_project_key),
        }
