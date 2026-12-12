use digital_paper::{
    document::{Document, Region},
    paper::{Animation, Change, Event, Motion, Paper, Point, Rejection, StrokeId},
    sheet::Sheet,
};
use hegel::{TestCase, generators as gs};
use inkmosphere_core::interaction::Camera;

fn line(id: u32) -> Vec<Point> {
    let y = id as i32 * 30;
    vec![Point(-200, y), Point(-40, y + 8), Point(300, y)]
}

fn draw(id: u32) -> Change {
    Change::Draw { points: line(id) }
}

fn apply(paper: &mut Paper, change: Change) {
    let base = paper.revision();
    assert_eq!(paper.apply(Event::new(base, change)), Ok(base + 1));
}

#[test]
fn nearest_segment_at_any_zoom_including_dots_crossings_and_endpoints() {
    let mut paper = Paper::default();
    for points in [
        vec![Point(-400, 30), Point(-100, 30)],
        vec![Point(-210, 10), Point(-210, 130)],
        vec![Point(-150, 90)],
        vec![Point(-400, 33), Point(-100, 33)],
    ] {
        apply(&mut paper, Change::Draw { points });
    }
    for scale in [0.5, 1., 2., 8.] {
        let mut view = Camera::default();
        view.pan([580., -23.]);
        view.zoom([320., 55.], scale);
        let hit = |x, y| view.erase(&paper, view.screen(Point(x, y)));
        let erase = |id| {
            Some(Change::Erase {
                stroke_id: StrokeId(id),
            })
        };
        assert_eq!(hit(-300, 30), erase(1));
        assert_eq!(hit(-300, 33), erase(4));
        assert_eq!(hit(-210, 30), erase(2));
        assert_eq!(hit(-210, 33), erase(4));
        assert_eq!(hit(-150, 90), erase(3));
        assert_eq!(hit(-100, 30), erase(1));
        assert_eq!(hit(-90, 30), None);
        assert_eq!(hit(-150, 100), None);
    }
}

#[test]
fn erasing_a_kept_arrow_and_undoing_it_restores_the_same_snapshot() {
    let mut paper = Paper::default();
    let lower = StrokeId(2);
    let arrow = StrokeId(1);
    apply(&mut paper, draw(1));
    apply(&mut paper, draw(2));
    apply(&mut paper, Motion::ArrowRight.change(arrow));
    let capture = |p: &Paper| Document::capture(p, None).unwrap().render().unwrap();
    let original = capture(&paper);
    apply(&mut paper, Change::Erase { stroke_id: arrow });
    let corrected = capture(&paper);
    assert!(original.data() != corrected.data());
    assert_eq!(paper.stroke(arrow), None);
    assert_eq!(paper.stroke(lower), Some(line(2).as_slice()));
    assert!(paper.animation().is_none());
    let top = Region::new(Point(-260, 5), Point(360, 55)).unwrap();
    assert!(Document::capture(&paper, Some(top)).is_err());
    let doc = Document::capture(&paper, None).unwrap();
    assert_eq!(doc.strokes.len(), 1);
    assert_eq!(doc.strokes[0].id, lower);
    apply(&mut paper, Motion::Reveal.change(lower));
    for _ in 0..2 {
        let undo = paper.undo().unwrap();
        apply(&mut paper, undo);
    }
    assert_eq!(paper.animation().unwrap().target, arrow);
    assert!(capture(&paper).data() == original.data());
    for _ in 0..2 {
        let redo = paper.redo().unwrap();
        apply(&mut paper, redo);
    }
    assert_eq!(paper.animation().unwrap().target, lower);
    assert!(capture(&paper).data() == corrected.data());
}

#[test]
fn older_out_of_order_motion_undo_still_reopens_and_history_rejects_wrong_targets() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("old.paper");
    let mut sheet = Sheet::open(&path).unwrap();
    for change in [
        draw(1),
        Motion::Reveal.change(StrokeId(1)),
        draw(3),
        Change::Undo { animation: 2 },
    ] {
        sheet
            .commit(Event::new(sheet.paper().revision(), change))
            .unwrap();
    }
    drop(sheet);
    let mut sheet = Sheet::open(&path).unwrap();
    assert_eq!(sheet.paper().undo(), Some(Change::UndoInk { edit: 3 }));
    assert!(sheet.paper().animation().is_none());
    let erase = Event::new(
        4,
        Change::Erase {
            stroke_id: StrokeId(1),
        },
    );
    sheet.commit(erase.clone()).unwrap();
    let saved = std::fs::read(&path).unwrap();
    for bad in [
        Change::Erase {
            stroke_id: StrokeId(1),
        },
        Change::Erase {
            stroke_id: StrokeId(2),
        },
        Change::UndoInk { edit: 3 },
        Change::Redo { edit: 2 },
        Motion::Reveal.change(StrokeId(1)),
        Change::UndoInk { edit: 0 },
        Change::Redo { edit: u32::MAX },
    ] {
        let invalid = Event::new(5, bad);
        assert_eq!(
            sheet.paper().clone().apply(invalid.clone()),
            Err(Rejection::Invalid)
        );
        assert!(sheet.commit(invalid).is_err());
    }
    assert!(
        sheet
            .commit(Event::new(
                4,
                Change::Erase {
                    stroke_id: StrokeId(3)
                }
            ))
            .is_err()
    );
    assert_eq!(sheet.commit(erase).unwrap(), 5);
    assert_eq!(std::fs::read(&path).unwrap(), saved);
}

// Compare the event log to a reference editor that stores a full copy of
// each version and moves a cursor through those copies.
#[hegel::test]
fn mixed_corrections_and_retries_match_saved_versions(tc: TestCase) {
    let mut paper = Paper::default();
    let mut versions = vec![(Vec::<StrokeId>::new(), None::<Animation>)];
    let mut cursor = 0;
    let mut log = vec![];
    let steps = tc.draw(gs::integers::<usize>().min_value(12).max_value(50));
    for _ in 0..steps {
        let rev = paper.revision() + 1;
        let (mut ids, mut motion) = versions[cursor].clone();
        let choice = tc.draw(gs::integers::<u8>().max_value(6));
        let change = match choice {
            0 | 1 if cursor > 0 => {
                cursor -= 1;
                paper.undo().unwrap()
            }
            2 if cursor + 1 < versions.len() => {
                cursor += 1;
                paper.redo().unwrap()
            }
            _ => {
                let next = if choice >= 4 && !ids.is_empty() {
                    let i = tc.draw(gs::integers::<usize>().max_value(ids.len() - 1));
                    let target = ids[i];
                    if choice == 6 && motion.is_none() {
                        motion = Some(Animation {
                            revision: rev,
                            target,
                            motion: Motion::ArrowRight,
                        });
                        Motion::ArrowRight.change(target)
                    } else {
                        motion = motion.filter(|a| a.target != target);
                        ids.remove(i);
                        Change::Erase { stroke_id: target }
                    }
                } else {
                    ids.push(StrokeId(rev));
                    draw(rev)
                };
                cursor += 1;
                versions.truncate(cursor);
                versions.push((ids, motion));
                next
            }
        };
        tc.event(match change {
            Change::Erase { .. } => "erase",
            Change::UndoInk { .. } => "undo ink",
            Change::Undo { .. } => "undo motion",
            Change::Redo { .. } => "redo",
            Change::Draw { .. } => "draw",
            _ => "keep motion",
        });
        let event = Event::new(rev - 1, change);
        assert_eq!(paper.apply(event.clone()), Ok(rev));
        log.push(event);
        let index = tc.draw(gs::integers::<usize>().max_value(log.len() - 1));
        assert_eq!(paper.apply(log[index].clone()), Ok(index as u32 + 1));
        let (ids, motion) = &versions[cursor];
        assert_eq!(paper.revision(), rev);
        assert_eq!(paper.animation(), *motion);
        assert_eq!(paper.undo().is_some(), cursor > 0);
        assert_eq!(paper.redo().is_some(), cursor + 1 < versions.len());
        assert!(paper.strokes().map(|(id, _)| id).eq(ids.iter().copied()));
        for id in ids {
            assert_eq!(paper.stroke(*id), Some(line(id.0).as_slice()));
        }
    }
    assert_eq!(Paper::replay(log), Ok(paper));
}
