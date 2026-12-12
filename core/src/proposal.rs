//! A canvas proposal names one already-read stroke and cannot express Keep.
use crate::paper::{Motion, StrokeId};
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Action {
    AnimateLeftToRight,
    AnimateArrowRight,
    Unclear,
    Unsupported,
}

impl Action {
    pub fn motion(self) -> Option<Motion> {
        match self {
            Self::AnimateLeftToRight => Some(Motion::Reveal),
            Self::AnimateArrowRight => Some(Motion::ArrowRight),
            Self::Unclear | Self::Unsupported => None,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Proposal {
    pub revision: u32,
    pub stroke_id: StrokeId,
    pub action: Action,
}

impl Proposal {
    pub fn check(&self, revision: u32, target: StrokeId) -> Result<(), &'static str> {
        if self.revision != revision {
            return Err("This selection is out of date. Send a fresh one.");
        }
        if self.stroke_id != target {
            return Err("The proposed line is outside the selection.");
        }
        Ok(())
    }
}
