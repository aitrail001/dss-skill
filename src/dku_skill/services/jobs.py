"""Recipe/job helpers."""

from __future__ import annotations

from typing import Any

from ..errors import ValidationError


class JobsService:
    """Wrap job-level inspection methods."""

    def __init__(self, project: Any) -> None:
        self.project = project

    def list(self) -> dict[str, Any]:
        if not hasattr(self.project, "list_jobs"):
            raise ValidationError("Connected project does not expose list_jobs().")
        jobs = list(self.project.list_jobs())
        return {
            "project_key": self.project.project_key,
            "jobs": [self._normalize_job(job) for job in jobs],
        }

    def get(self, job_id: str) -> dict[str, Any]:
        if not job_id:
            raise ValidationError("job_id is required.")
        if not hasattr(self.project, "get_job"):
            raise ValidationError("Connected project does not expose get_job().")
        job = self.project.get_job(job_id)
        return {
            "project_key": self.project.project_key,
            "job_id": job_id,
            "status": job.get_status() if hasattr(job, "get_status") else None,
            "job": job,
        }

    @staticmethod
    def _normalize_job(job: Any) -> dict[str, Any]:
        if hasattr(job, "job_id") and hasattr(job, "get_status"):
            return {
                "job_id": job.job_id,
                "status": job.get_status(),
            }
        if isinstance(job, dict):
            return {
                "job_id": job.get("id") or job.get("job_id") or job.get("name"),
                "status": job.get("status"),
            }
        return {"job": job}

    def run(self, recipe_name: str, *, dry_run: bool = True) -> dict[str, Any]:
        if not recipe_name:
            raise ValidationError("recipe_name is required.")
        if dry_run:
            return {
                "project_key": self.project.project_key,
                "recipe_name": recipe_name,
                "changed": True,
                "dry_run": True,
                "next_step": "Re-run with --apply to execute recipe run.",
            }
        if not hasattr(self.project, "run_recipe"):
            raise ValidationError("Connected project does not expose run_recipe().")
        result = self.project.run_recipe(recipe_name)
        return {
            "project_key": self.project.project_key,
            "recipe_name": recipe_name,
            "changed": True,
            "applied": True,
            "dry_run": False,
            "run": result,
        }
