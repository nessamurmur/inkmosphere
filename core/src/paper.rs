use serde::{Deserialize, Serialize};
use std::collections::BTreeSet;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct Point(pub i32, pub i32);

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
pub struct StrokeId(pub u32);

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
pub enum Change {
    Draw {
        points: Vec<Point>,
    },
    Erase {
        stroke_id: StrokeId,
    },
    #[serde(rename = "animate_left_to_right")]
    Animate {
        stroke_id: StrokeId,
    },
    AnimateArrowRight {
        stroke_id: StrokeId,
    },
    Undo {
        animation: u32,
    },
    UndoInk {
        edit: u32,
    },
    Redo {
        edit: u32,
    },
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Event {
    pub id: String,
    pub base: u32,
    pub change: Change,
}

impl Event {
    // The browser supplies its own ID from crypto.getRandomValues.
    #[cfg(not(all(target_arch = "wasm32", target_os = "unknown")))]
    pub fn new(base: u32, change: Change) -> Self {
        let id = uuid::Uuid::new_v4().to_string();
        Self { id, base, change }
    }
}

#[derive(Debug, Copy, Clone, PartialEq, Eq)]
pub enum Motion {
    Reveal,
    ArrowRight,
}

impl Motion {
    pub fn change(self, stroke_id: StrokeId) -> Change {
        match self {
            Self::Reveal => Change::Animate { stroke_id },
            Self::ArrowRight => Change::AnimateArrowRight { stroke_id },
        }
    }
}

#[derive(Debug, Copy, Clone, PartialEq, Eq)]
pub struct Animation {
    pub revision: u32,
    pub target: StrokeId,
    pub motion: Motion,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Rejection {
    Stale,
    IdConflict,
    Invalid,
}

/// The revision of a draw is its stable stroke ID. Edits never rewrite a draw.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Paper {
    events: Vec<Event>,
    visible: BTreeSet<StrokeId>,
    // Only original draws, erasures and accepted motions go on these stacks.
    past: Vec<u32>,
    future: Vec<u32>,
}

impl Paper {
    pub fn revision(&self) -> u32 {
        self.events.len() as u32
    }

    pub fn animation(&self) -> Option<Animation> {
        self.past.iter().rev().find_map(|&revision| {
            let (target, motion) = match self.edit(revision) {
                Change::Animate { stroke_id } => (*stroke_id, Motion::Reveal),
                Change::AnimateArrowRight { stroke_id } => (*stroke_id, Motion::ArrowRight),
                _ => return None,
            };
            self.visible.contains(&target).then_some(Animation {
                revision,
                target,
                motion,
            })
        })
    }

    fn edit(&self, revision: u32) -> &Change {
        &self.events[revision as usize - 1].change
    }

    pub fn undo(&self) -> Option<Change> {
        let &edit = self.past.last()?;
        Some(match self.edit(edit) {
            Change::Draw { .. } | Change::Erase { .. } => Change::UndoInk { edit },
            _ => Change::Undo { animation: edit },
        })
    }

    pub fn redo(&self) -> Option<Change> {
        self.future.last().map(|&edit| Change::Redo { edit })
    }

    pub fn strokes(&self) -> impl Iterator<Item = (StrokeId, &[Point])> {
        self.visible.iter().map(|&id| (id, self.points(id)))
    }

    fn points(&self, id: StrokeId) -> &[Point] {
        match self.edit(id.0) {
            Change::Draw { points } => points,
            _ => unreachable!("only draw revisions are stroke IDs"),
        }
    }

    fn project(&mut self, edit: u32, forward: bool) {
        let (stroke, visible) = match self.edit(edit) {
            Change::Draw { .. } => (StrokeId(edit), forward),
            Change::Erase { stroke_id } => (*stroke_id, !forward),
            _ => return,
        };
        if visible {
            self.visible.insert(stroke);
        } else {
            self.visible.remove(&stroke);
        }
    }

    pub fn bounds(&self) -> Option<(Point, Point)> {
        let mut points = self.strokes().flat_map(|(_, p)| p);
        let &first = points.next()?;
        let mut min = first;
        let mut max = first;
        for &Point(x, y) in points {
            min = Point(min.0.min(x), min.1.min(y));
            max = Point(max.0.max(x), max.1.max(y));
        }
        Some((min, max))
    }

    pub fn stroke(&self, id: StrokeId) -> Option<&[Point]> {
        self.visible.contains(&id).then(|| self.points(id))
    }

    pub fn replay(events: Vec<Event>) -> Result<Self, Rejection> {
        let mut paper = Self::default();
        for event in events {
            paper.apply(event)?;
        }
        Ok(paper)
    }

    /// A retry acknowledges its original revision, even after a later undo.
    pub fn apply(&mut self, event: Event) -> Result<u32, Rejection> {
        if let Some(old) = self.events.iter().find(|e| e.id == event.id) {
            return if old == &event {
                Ok(old.base + 1)
            } else {
                Err(Rejection::IdConflict)
            };
        }
        if event.base != self.revision() {
            return Err(Rejection::Stale);
        }
        let revision = event.base.checked_add(1).ok_or(Rejection::Invalid)?;
        if event.id.is_empty() || event.id.len() > 64 {
            return Err(Rejection::Invalid);
        }
        match &event.change {
            Change::UndoInk { edit } if self.undo().as_ref() == Some(&event.change) => {
                self.project(*edit, false);
                self.past.pop();
                self.future.push(*edit);
            }
            Change::Undo { animation }
                if self.animation().is_some_and(|a| a.revision == *animation) =>
            {
                // Older pages could undo a kept motion after drawing more ink.
                self.past.retain(|rev| rev != animation);
                self.future.push(*animation);
            }
            Change::Redo { edit } if self.future.last() == Some(edit) => {
                self.project(*edit, true);
                self.future.pop();
                self.past.push(*edit);
            }
            change => {
                let valid = match change {
                    Change::Draw { points } => valid_stroke(points),
                    Change::Erase { stroke_id } => self.visible.contains(stroke_id),
                    Change::Animate { stroke_id } | Change::AnimateArrowRight { stroke_id } => {
                        self.animation().is_none() && self.stroke(*stroke_id).is_some_and(has_width)
                    }
                    _ => false,
                };
                if !valid {
                    return Err(Rejection::Invalid);
                }
                self.events.push(event);
                self.project(revision, true);
                self.past.push(revision);
                self.future.clear();
                return Ok(revision);
            }
        }
        self.events.push(event);
        Ok(revision)
    }
}

pub fn valid_stroke(points: &[Point]) -> bool {
    (1..=16_384).contains(&points.len())
        && points
            .iter()
            .all(|p| p.0.unsigned_abs() <= 4_000_000 && p.1.unsigned_abs() <= 4_000_000)
}

pub fn has_width(points: &[Point]) -> bool {
    points.iter().any(|p| p.0 != points[0].0)
}
