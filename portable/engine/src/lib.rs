//! A small JSON bridge for the same Paper and cropped snapshots as the native app.
//! The host owns persistence, the microphone, and the decision to send or keep.
use base64::{Engine, engine::general_purpose::STANDARD};
use inkmosphere_core::{
    document::{Document, Region},
    interaction::Camera,
    paper::{Event, Motion, Paper, Point},
    proposal::Proposal,
    selection::{Gesture, interpret},
};
use serde::Deserialize;
use serde_json::{Value, json};

#[derive(Deserialize)]
#[serde(tag = "op", rename_all = "snake_case", deny_unknown_fields)]
pub enum Request {
    Load {
        events: Vec<Event>,
    },
    Apply {
        event: Event,
    },
    Undo,
    Redo,
    Erase {
        at: [f32; 2],
        offset: [f32; 2],
        scale: f32,
    },
    Keep {
        proposal: Proposal,
        target: u32,
    },
    Capture {
        region: Option<[Point; 2]>,
    },
    Line {
        circle: Vec<Point>,
        note: Vec<Vec<Point>>,
    },
}

pub fn call(p: &mut Paper, request: Request) -> Result<Value, String> {
    match request {
        Request::Load { events } => {
            *p = Paper::replay(events).map_err(|_| "Invalid history")?;
        }
        Request::Apply { event } => {
            p.apply(event).map_err(|_| "Stale or invalid edit")?;
        }
        Request::Erase { at, offset, scale } => {
            let mut camera = Camera::default();
            camera.zoom([0., 0.], scale);
            camera.pan(offset);
            return Ok(json!(camera.erase(p, at)));
        }
        Request::Undo => return Ok(json!(p.undo())),
        Request::Redo => return Ok(json!(p.redo())),
        Request::Keep { proposal, target } => {
            proposal.check(p.revision(), inkmosphere_core::paper::StrokeId(target))?;
            let motion = proposal
                .action
                .motion()
                .ok_or("There is no motion to keep")?;
            return Ok(json!(motion.change(proposal.stroke_id)));
        }
        Request::Capture { region } => {
            let area = match region {
                Some([a, b]) => Some(Region::new(a, b).ok_or("Select a larger area")?),
                None => None,
            };
            let doc = Document::capture(p, area).map_err(|e| e.to_string())?;
            let image = doc.render().map_err(|e| e.to_string())?;
            let png = image.encode_png().map_err(|e| e.to_string())?;
            return Ok(json!({"png":STANDARD.encode(png),"ink":doc}));
        }
        Request::Line { circle, note } => {
            let mut draft = match interpret(p, &circle) {
                Gesture::Selected(draft) => draft,
                _ => return Err("Circle just one complete line".into()),
            };
            draft.note = note;
            let selection = draft.capture(p).map_err(|e| e.to_string())?;
            return Ok(
                json!({"png":selection.png, "ink":{"scope":"line", "revision":selection.revision,
              "stroke_id":selection.stroke_ids[0]}}),
            );
        }
    }
    let strokes: Vec<_> = p
        .strokes()
        .map(|(id, points)| json!({"id":id,"points":points}))
        .collect();
    let animation = p.animation().map(|a| {
        json!({"stroke_id":a.target,"action":match a.motion {
            Motion::ArrowRight => "animate_arrow_right",
            Motion::Reveal => "animate_left_to_right",
        }})
    });
    Ok(json!({"revision":p.revision(), "strokes":strokes, "animation":animation}))
}

#[cfg(target_arch = "wasm32")]
mod wasm {
    use super::*;
    use std::cell::RefCell;

    thread_local! {
        static PAPER: RefCell<Paper> = RefCell::new(Paper::default());
        static BUFFER: RefCell<Vec<u8>> = const { RefCell::new(Vec::new()) };
    }

    // One synchronous call at a time. The host copies the result before the next input.
    #[unsafe(no_mangle)]
    pub extern "C" fn input(len: usize) -> *mut u8 {
        BUFFER.with_borrow_mut(|buf| {
            buf.resize(len, 0);
            buf.as_mut_ptr()
        })
    }

    #[unsafe(no_mangle)]
    pub extern "C" fn run() -> usize {
        BUFFER.with_borrow_mut(|buf| {
            let response = serde_json::from_slice(buf)
                .map_err(|e| e.to_string())
                .and_then(|req| PAPER.with_borrow_mut(|p| call(p, req)))
                .unwrap_or_else(|e| json!({"error":e}));
            *buf = serde_json::to_vec(&response).unwrap();
            buf.len()
        })
    }

    #[unsafe(no_mangle)]
    pub extern "C" fn output() -> *const u8 {
        BUFFER.with_borrow(|buf| buf.as_ptr())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use inkmosphere_core::paper::Change;
    #[test]
    fn an_invalid_crop_never_widens_and_a_replayed_event_is_idempotent() {
        let mut p = Paper::default();
        let e = Event {
            id: "first".into(),
            base: 0,
            change: Change::Draw {
                points: vec![Point(3, 4), Point(80, 75)],
            },
        };
        for _ in 0..2 {
            let r = call(&mut p, Request::Apply { event: e.clone() }).unwrap();
            assert_eq!(r["revision"], 1);
        }
        let invalid = [Point(3, 4), Point(4, 5)];
        assert!(
            call(
                &mut p,
                Request::Capture {
                    region: Some(invalid)
                }
            )
            .is_err()
        );
        let full = call(&mut p, Request::Capture { region: None }).unwrap();
        assert_eq!(full["ink"]["scope"], "sheet");
    }
}
