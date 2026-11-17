//! Engine orchestration: recover → plan → download → stage → apply → commit (§3.1, §3.7), and the
//! download-only pre-download of a scheduled release (§3.13).

use std::collections::HashSet;

use serde::Serialize;

use crate::apply::{self, ApplyOptions, Recovery};
use crate::download::{self, DownloadOptions, DownloadReport};
use crate::error::{Error, Result};
use crate::plan::{self, Plan, PlanInput, PlanMode};
use crate::predownload::{self, Record};
use crate::state::{Meta, State};

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Outcome {
    #[serde(skip)]
    pub recovery: Option<Recovery>,
    pub plan: Plan,
    pub download: Option<DownloadReport>,
    pub applied: bool,
}

/// Delete `.part` files whose hash is not needed by the plan (§3.5 step 1). A pending pre-download's
/// partial objects are kept (§3.13): a hotfix applied before go-live must not cost its progress.
pub fn prune_parts(meta: &Meta, plan: &Plan) {
    let protected = crate::predownload::protected_hashes(meta);
    let keep: HashSet<&str> = plan
        .objects
        .iter()
        .map(|o| o.sha256.as_str())
        .chain(protected.iter().map(String::as_str))
        .collect();
    if let Ok(rd) = std::fs::read_dir(meta.downloads()) {
        for e in rd.flatten() {
            let name = e.file_name().to_string_lossy().to_string();
            if let Some(sha) = name.strip_suffix(".part")
                && !keep.contains(sha)
            {
                let _ = std::fs::remove_file(e.path());
            }
        }
    }
}

/// Recover, plan and (unless `Verify`) download + apply.
pub async fn run(
    input: &PlanInput<'_>,
    dl: Option<DownloadOptions>,
    ap: &ApplyOptions,
) -> Result<Outcome> {
    let meta = Meta::new(input.root);
    let recovery = apply::recover(input.root, &ap.failpoints)?;
    let state = State::load(&meta)?;
    let plan = plan::plan(input, state.as_ref())?;
    if input.mode == PlanMode::Verify {
        return Ok(Outcome {
            recovery: Some(recovery),
            plan,
            download: None,
            applied: false,
        });
    }
    prune_parts(&meta, &plan);
    let mut report = None;
    if !plan.objects.is_empty() {
        let opts = dl
            .ok_or_else(|| Error::Internal("plan needs downloads but no feed configured".into()))?;
        report = Some(download::download_objects(&meta.downloads(), &plan.objects, opts).await?);
    }
    let applied = plan.needs_state_write;
    apply::apply(&meta, &plan, ap)?;
    Ok(Outcome {
        recovery: Some(recovery),
        plan,
        download: report,
        applied,
    })
}

#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct PredownloadOutcome {
    pub record: Record,
    pub download: Option<DownloadReport>,
}

/// Pre-download a scheduled release (§3.13): recover, plan it against the profile, record it in
/// `predownload.json`, then download the missing objects into `downloads/` (hash-verified, resumable, paused by
/// `dl.cancel`). **Never applies**: the game folder and `state.json` are not touched, so nothing unreleased
/// can be loaded by the game. A record of another release is discarded first (except objects this one shares).
pub async fn predownload(input: &PlanInput<'_>, dl: DownloadOptions) -> Result<PredownloadOutcome> {
    let m = input.manifest;
    if m.go_live.is_none() {
        return Err(Error::Internal(format!(
            "release {} is not scheduled (no goLive)",
            m.version
        )));
    }
    let meta = Meta::new(input.root);
    apply::recover(input.root, &Default::default())?;
    let state = State::load(&meta)?;
    if input.mode != PlanMode::Update {
        return Err(Error::Internal("pre-download plans in update mode".into()));
    }
    let plan = plan::plan(input, state.as_ref())?;
    let mut record = Record::for_plan(m, &plan);
    if let Some(old) = Record::load(&meta)
        && !old.is_for(m)
    {
        let keep: HashSet<String> = record.objects.iter().map(|o| o.sha256.clone()).collect();
        predownload::discard(&meta, &keep)?;
    }
    // written before downloading so a hotfix update in between keeps these .part files (prune_parts)
    record.save(&meta)?;
    let mut report = None;
    if !plan.objects.is_empty() {
        report = Some(download::download_objects(&meta.downloads(), &plan.objects, dl).await?);
    }
    record.complete = true;
    record.updated_at = crate::now_rfc3339();
    record.save(&meta)?;
    Ok(PredownloadOutcome {
        record,
        download: report,
    })
}
