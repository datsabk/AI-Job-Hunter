"""Tests for the job-detail formatter and link resolver used by the TUI popup."""

from aijobhunter.models import ApplyChannel, ApplyDraft, Job, JobScore
from aijobhunter.tui.detail import format_job_detail, job_link


def test_job_link_prefers_apply_link():
    job = Job(source="s", external_id="1", url="http://u", apply_link="http://apply")
    assert job_link(job) == "http://apply"


def test_job_link_falls_back_to_url():
    job = Job(source="s", external_id="1", url="http://u")
    assert job_link(job) == "http://u"


def test_format_job_detail_includes_full_untruncated_description():
    desc = "lorem " * 1000  # ~6000 chars, well past the old 2000 cap
    job = Job(
        source="s",
        external_id="1",
        url="http://u",
        title="Platform Engineer",
        company="Acme",
        location="Remote",
        description=desc,
        matched_keywords=["python", "kubernetes"],
        keyword_score=2,
    )
    out = format_job_detail(job, None, None)
    assert "Platform Engineer" in out
    assert "Acme" in out
    assert "python" in out
    assert desc.strip() in out  # nothing truncated


def test_format_job_detail_with_score_and_draft():
    job = Job(source="s", external_id="1", url="http://u", title="Engineer")
    score = JobScore(fit_score=88, reason="strong platform match")
    draft = ApplyDraft(
        channel=ApplyChannel.EXTERNAL_LINK, target="http://apply", artifact_path="out/drafts/x.eml"
    )
    out = format_job_detail(job, score, draft)
    assert "88" in out
    assert "strong platform match" in out
    assert "out/drafts/x.eml" in out
