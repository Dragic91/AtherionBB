//! Engine orchestration: recover → plan → download → stage → apply → commit (§3.1, §3.7).

use std::collections::HashSet;

use serde::Serialize;

use crate::apply::{self, ApplyOptions, Recovery};
use crate::download::{self, DownloadOptions, DownloadReport};
use crate::error::{Error, Result};
use crate::plan::{self, Plan, PlanInput, PlanMode};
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

/// Delete `.part` files whose hash is not needed by the plan (§3.5 step 1).
pub fn prune_parts(meta: &Meta, plan: &Plan) {
    let keep: HashSet<&str> = plan.objects.iter().map(|o| o.sha256.as_str()).collect();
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
