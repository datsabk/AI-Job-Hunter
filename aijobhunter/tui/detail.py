"""Pure helpers for the job-detail popup — text formatting and link resolution.

Kept free of Textual so they can be unit-tested; the modal screen in ``app`` is
a thin shell over these.
"""

from __future__ import annotations

from typing import Optional

from ..models import ApplyDraft, Job, JobScore


def job_link(job: Job) -> str:
    """The best URL to open for a job: its apply link, else the posting URL."""
    return job.apply_link or job.url


def format_job_detail(
    job: Job, score: Optional[JobScore], draft: Optional[ApplyDraft]
) -> str:
    """Build the full (untruncated) detail text for the popup, with Rich markup."""
    parts = [
        f"[b]{job.title or '?'}[/b] — {job.company or '?'} ({job.location or '—'})",
        f"score {job.keyword_score} · matched: {', '.join(job.matched_keywords) or '—'}",
        f"source: {job.source}",
        f"link: {job_link(job)}",
    ]
    if job.salary:
        parts.append(f"salary: {job.salary}")
    if job.remote:
        parts.append(f"remote: {job.remote}")
    if score:
        parts.append("")
        parts.append(f"[b]Fit {score.fit_score}/100[/b]: {score.reason}")
    if draft:
        parts.append("")
        parts.append(f"Draft ({draft.channel.value}) → {draft.artifact_path or draft.target}")
        if draft.notes:
            parts.append(f"  {draft.notes}")
    parts.append("")
    parts.append(job.description or "(no description)")
    return "\n".join(parts)
