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
    PreviewInk {
        region: Option<[Point; 2]>,
        revision: u32,
        points: Vec<Point>,
    },
    Circle {
        circle: Vec<Point>,
    },
    Line {
        circle: Vec<Point>,
        note: Vec<Vec<Point>>,
        voice: Option<String>,
    },
}

fn crop(region: Option<[Point; 2]>) -> Result<Option<Region>, String> {
    region
        .map(|[a, b]| Region::new(a, b).ok_or_else(|| "Select a larger area".into()))
        .transpose()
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
        Request::PreviewInk {
            region,
            revision,
            points,
        } => {
            let change = Document::preview_ink(p, crop(region)?, revision, points)
                .map_err(|e| e.to_string())?;
            return Ok(json!(change));
        }
        Request::Capture { region } => {
            let doc = Document::capture(p, crop(region)?).map_err(|e| e.to_string())?;
            let image = doc.render().map_err(|e| e.to_string())?;
            let png = image.encode_png().map_err(|e| e.to_string())?;
            return Ok(json!({"png":STANDARD.encode(png),"ink":doc}));
        }
        Request::Circle { circle } => {
            return match interpret(p, &circle) {
                Gesture::Selected(draft) => Ok(json!(draft.target)),
                _ => Err("Circle just one complete line".into()),
            };
        }
        Request::Line {
            circle,
            note,
            voice,
        } => {
            let mut draft = match interpret(p, &circle) {
                Gesture::Selected(draft) => draft,
                _ => return Err("Circle just one complete line".into()),
            };
            draft.note = note;
            if draft.note.is_empty() && voice.as_deref().is_none_or(|s| s.trim().is_empty()) {
                return Err("Write or dictate a request for this line".into());
            }
            let image = draft
                .render_requested(p, voice.as_deref())
                .map_err(|e| e.to_string())?;
            let png = image.encode_png().map_err(|e| e.to_string())?;
            return Ok(
                json!({"png":STANDARD.encode(png), "ink":{"scope":"line", "revision":draft.revision,
              "stroke_id":draft.target}}),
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
    fn review_only_maps_the_original_crop_and_never_writes_the_journal() {
        let mut p = Paper::default();
        for x in [-9000, 100] {
            p.apply(Event::new(
                p.revision(),
                Change::Draw {
                    points: vec![Point(x, 20), Point(x + 30, 120)],
                },
            ))
            .unwrap();
        }
        let region = Some([Point(-8900, 150), Point(-9100, 0)]);
        let preview = |region, revision, points| Request::PreviewInk {
            region,
            revision,
            points,
        };
        let arrow = vec![Point(100, 20), Point(200, 150)];
        let before = call(&mut p, Request::Capture { region }).unwrap();
        assert!(before["ink"].get("origin").is_none());
        assert_eq!(before["ink"]["strokes"].as_array().unwrap().len(), 1);
        let offer = call(&mut p, preview(region, 2, arrow.clone())).unwrap();
        assert_eq!(
            offer,
            json!({"kind":"draw","points":[[-9000,20],[-8900,150]]})
        );
        assert_eq!(call(&mut p, Request::Capture { region }).unwrap(), before);
        assert_eq!(p.revision(), 2);
        assert!(call(&mut p, preview(Some([Point(0, 0); 2]), 2, arrow.clone())).is_err());
        for points in [
            vec![],
            vec![Point(1, 1)],
            vec![Point(0, 0); 2],
            vec![Point(-1, 1), Point(1, 1)],
            vec![Point(0, 0), Point(201, 10)],
            vec![Point(0, 0), Point(190, 151)],
            (0..513).map(|i| Point(i % 65, 3)).collect(),
        ] {
            assert!(call(&mut p, preview(region, 2, points)).is_err());
        }
        let event = Event::new(2, serde_json::from_value(offer).unwrap());
        p.apply(event.clone()).unwrap();
        p.apply(event).unwrap();
        assert_eq!(p.revision(), 3);
        assert!(call(&mut p, preview(region, 2, arrow)).is_err());
        let undo = p.undo().unwrap();
        p.apply(Event::new(3, undo)).unwrap();
        assert_eq!(
            call(&mut p, Request::Capture { region }).unwrap()["png"],
            before["png"]
        );
        assert_eq!(p.strokes().count(), 2);
    }

    #[test]
    fn full_page_preview_reuses_the_snapshot_padding_and_respects_world_bounds() {
        let mut p = Paper::default();
        p.apply(Event::new(
            0,
            Change::Draw {
                points: vec![Point(-4_000_000, 1), Point(-30, -60)],
            },
        ))
        .unwrap();
        let preview = |x| Request::PreviewInk {
            region: None,
            revision: 1,
            points: vec![Point(x, 18), Point(45, 79)],
        };
        assert!(call(&mut p, preview(17)).is_err());
        assert_eq!(
            call(&mut p, preview(18)).unwrap(),
            json!({"kind":"draw","points":[[-4000000,-60],[-3999973,1]]})
        );
        assert_eq!(p.revision(), 1);
    }

    #[test]
    fn voice_can_replace_handwriting_but_cannot_pick_the_target_or_approve_it() {
        let mut paper = Paper::default();
        for y in [30, 130] {
            let change = Change::Draw {
                points: vec![Point(10, y), Point(115, y)],
            };
            paper.apply(Event::new(paper.revision(), change)).unwrap();
        }
        let circle = vec![
            Point(0, 0),
            Point(127, 0),
            Point(127, 60),
            Point(0, 60),
            Point(0, 0),
        ];
        let capture = |voice| Request::Line {
            circle: circle.clone(),
            note: vec![],
            voice,
        };
        assert!(call(&mut paper, capture(None)).is_err());
        assert!(call(&mut paper, capture(Some(" ".into()))).is_err());
        let shot = call(&mut paper, capture(Some("Move to the right".into()))).unwrap();
        assert_eq!(shot["ink"]["stroke_id"], 1);
        assert_eq!(shot["ink"]["revision"], 2);
        assert!(paper.animation().is_none());
        assert_eq!(paper.revision(), 2);
        let mut ambiguous = circle;
        ambiguous[2].1 = 150;
        ambiguous[3].1 = 150;
        assert!(
            call(
                &mut paper,
                Request::Line {
                    circle: ambiguous,
                    note: vec![],
                    voice: Some("Move to the right".into())
                }
            )
            .is_err()
        );
        assert_eq!(paper.revision(), 2);
    }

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
