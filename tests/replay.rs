use digital_paper::paper::{Change, Event, Paper, Point, Rejection, StrokeId};

#[test]
fn retry_after_undo_does_not_resurrect_animation() {
    let mut paper = Paper::default();
    let ink = Event::new(
        0,
        Change::Draw {
            points: vec![Point(60, 20), Point(10, 25)],
        },
    );
    paper.apply(ink).unwrap();
    let original = paper.clone();
    let keep = Event::new(
        1,
        Change::Animate {
            stroke_id: StrokeId(1),
        },
    );
    paper.apply(keep.clone()).unwrap();
    paper
        .apply(Event::new(2, Change::Undo { animation: 2 }))
        .unwrap();
    assert_eq!(paper.apply(keep), Ok(2));
    assert_eq!(paper.revision(), 3);
    assert!(paper.strokes().eq(original.strokes()));
    assert!(paper.animation().is_none());
}

#[test]
fn stale_preview_cannot_erase_new_ink() {
    let mut paper = Paper::default();
    for base in [0, 1] {
        paper
            .apply(Event::new(
                base,
                Change::Draw {
                    points: vec![Point(40, 10 + base as i32), Point(260, 25 + base as i32)],
                },
            ))
            .unwrap();
    }
    let before = paper.clone();
    let keep = Event::new(
        1,
        Change::Animate {
            stroke_id: StrokeId(1),
        },
    );
    assert_eq!(paper.apply(keep), Err(Rejection::Stale));
    assert_eq!(paper, before);
}
