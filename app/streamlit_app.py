"""Minimal Streamlit UI for the candidate transformer.

Intentionally thin (the assignment marks the I/O surface as lower priority): pick
sample sources or upload your own, choose/edit an output config, run the pipeline,
and inspect the projected profile, its provenance, and any source errors.

Run with:  streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile

import streamlit as st

# Make the package importable when run via `streamlit run`.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from candidate_transformer.config import ConfigError, load_config  # noqa: E402
from candidate_transformer.models import SourceType  # noqa: E402
from candidate_transformer.pipeline import SourceInput, run_pipeline  # noqa: E402

SAMPLE = os.path.join(ROOT, "data", "sample")
CONFIGS = os.path.join(ROOT, "configs")

st.set_page_config(page_title="Candidate Transformer", layout="wide")
st.title("Multi-Source Candidate Data Transformer")
st.caption("Sources emit claims -> canonical record by deterministic reconciliation -> config-driven projection.")


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


with st.sidebar:
    st.header("Inputs")
    use_sample = st.toggle("Use bundled sample inputs", value=True)

    csv_path = linkedin_path = notes_path = None
    tmpdir = tempfile.mkdtemp(prefix="ct_ui_")

    if use_sample:
        if st.checkbox("Recruiter CSV", value=True):
            csv_path = os.path.join(SAMPLE, "recruiter.csv")
        if st.checkbox("LinkedIn (JSON)", value=True):
            linkedin_path = os.path.join(SAMPLE, "linkedin")
        if st.checkbox("Recruiter notes (.txt)", value=True):
            notes_path = os.path.join(SAMPLE, "notes")
    else:
        csv_file = st.file_uploader("Recruiter CSV", type=["csv"])
        if csv_file:
            csv_path = os.path.join(tmpdir, "recruiter.csv")
            with open(csv_path, "wb") as fh:
                fh.write(csv_file.getbuffer())

        li_files = st.file_uploader("LinkedIn JSON", type=["json"], accept_multiple_files=True)
        if li_files:
            linkedin_path = os.path.join(tmpdir, "linkedin")
            os.makedirs(linkedin_path, exist_ok=True)
            for f in li_files:
                with open(os.path.join(linkedin_path, f.name), "wb") as fh:
                    fh.write(f.getbuffer())

        notes_files = st.file_uploader("Recruiter notes .txt", type=["txt"], accept_multiple_files=True)
        if notes_files:
            notes_path = os.path.join(tmpdir, "notes")
            os.makedirs(notes_path, exist_ok=True)
            for f in notes_files:
                with open(os.path.join(notes_path, f.name), "wb") as fh:
                    fh.write(f.getbuffer())

    st.header("Output config")
    preset = st.selectbox(
        "Preset",
        ["default", "custom_minimal", "custom_strict", "(edit below)"],
    )
    default_text = ""
    if preset != "(edit below)":
        default_text = _read(os.path.join(CONFIGS, f"{preset}.json"))
    config_text = st.text_area("Config JSON", value=default_text, height=260)


inputs = []
if csv_path:
    inputs.append(SourceInput(SourceType.RECRUITER_CSV, csv_path))
if linkedin_path:
    inputs.append(SourceInput(SourceType.LINKEDIN, linkedin_path))
if notes_path:
    inputs.append(SourceInput(SourceType.RECRUITER_NOTES, notes_path))

if not inputs:
    st.info("Pick at least one source in the sidebar.")
    st.stop()

try:
    config = load_config(json.loads(config_text) if config_text.strip() else None)
except (json.JSONDecodeError, ConfigError) as exc:
    st.error(f"Config error: {exc}")
    st.stop()

result = run_pipeline(inputs, config)

c1, c2, c3 = st.columns(3)
c1.metric("Profiles", len(result.candidates))
c2.metric("Claims processed", result.claim_count)
c3.metric("Source notes/errors", len(result.source_errors))

if result.source_errors:
    with st.expander("Source notes & errors (robustness)", expanded=False):
        for err in result.source_errors:
            st.write(f"- **{err.source_label}** @ `{err.stage}`: {err.message}")

for cand in result.candidates:
    title = cand.profile.candidate_id or "(unknown)"
    conf = cand.profile.overall_confidence
    with st.expander(f"{cand.profile.full_name or title}  -  confidence {conf:.2f}", expanded=True):
        left, right = st.columns(2)
        with left:
            st.subheader("Projected output")
            st.json(cand.output)
            if cand.validation_errors:
                st.error("Validation:\n" + "\n".join(cand.validation_errors))
            else:
                st.success("Schema-valid against requested config")
        with right:
            st.subheader("Provenance (where each value came from)")
            # Stringify the value column: it mixes ints (years) and strings,
            # which Arrow can't serialize as a single-typed column.
            prov_rows = [
                {
                    "field": p.field,
                    "source": p.source,
                    "method": p.method,
                    "value": "" if p.value is None else str(p.value),
                    "won": p.won,
                }
                for p in cand.profile.provenance
            ]
            st.dataframe(prov_rows, width="stretch", hide_index=True)
            if cand.profile.quarantined:
                st.subheader("Quarantined claims (rejected, never invented)")
                st.dataframe(
                    [
                        {
                            "field": c.field_path,
                            "raw": "" if c.raw_value is None else str(c.raw_value),
                            "reason": c.quarantine_reason,
                        }
                        for c in cand.profile.quarantined
                    ],
                    width="stretch",
                    hide_index=True,
                )

st.download_button(
    "Download all projected profiles (JSON)",
    data=json.dumps([c.output for c in result.candidates], indent=2),
    file_name="profiles.json",
    mime="application/json",
)
