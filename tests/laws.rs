use digital_paper::paper::{Change, Event, Paper, Point, Rejection, StrokeId};
use hegel::{TestCase, generators as gs};

#[hegel::test]
fn edits_are_revision_bound_and_retries_do_not_change_ink(tc: TestCase) {
    let count = tc.draw(gs::integers::<u32>().min_value(2).max_value(12));
    let mut log = vec![];
    let mut paper = Paper::default();
    for base in 0..count {
        let x = tc.draw(gs::integers::<i32>().min_value(-50_000).max_value(1024));
        let y = tc.draw(gs::integers::<i32>().min_value(-50_000).max_value(50_000));
        let ink = Event::new(
            base,
            Change::Draw {
                points: vec![Point(x, y), Point(2049 - x, y + 10)],
            },
        );
        log.push(ink.clone());
        assert_eq!(paper.apply(ink), Ok(base + 1));
    }
    let target = StrokeId(tc.draw(gs::integers::<u32>().min_value(1).max_value(count)));
    let original = paper.clone();
    let stale = tc.draw(gs::integers::<u32>().max_value(count - 1));
    let edit = if tc.draw(gs::booleans()) {
        Change::AnimateArrowRight { stroke_id: target }
    } else {
        Change::Animate { stroke_id: target }
    };
    assert_eq!(
        paper.apply(Event::new(stale, edit.clone())),
        Err(Rejection::Stale)
    );
    assert_eq!(paper, original);

    let keep = Event::new(count, edit);
    assert_eq!(paper.apply(keep.clone()), Ok(count + 1));
    assert_eq!(paper.animation().unwrap().target, target);
    assert!(paper.strokes().eq(original.strokes()));
    log.push(keep.clone());
    let mut recovered = Paper::replay(log.clone()).unwrap();
    let retries = tc.draw(gs::integers::<u8>().min_value(1).max_value(10));
    for _ in 0..retries {
        assert_eq!(recovered.apply(keep.clone()), Ok(count + 1));
        assert_eq!(recovered, paper);
    }
    let undo = Event::new(
        count + 1,
        Change::Undo {
            animation: count + 1,
        },
    );
    recovered.apply(undo.clone()).unwrap();
    log.extend([undo.clone(), keep.clone(), undo]);
    assert_eq!(Paper::replay(log), Ok(recovered.clone()));
    assert!(recovered.strokes().eq(original.strokes()));
    assert!(recovered.animation().is_none());
    assert_eq!(recovered.revision(), count + 2);
}

#[test]
fn a_reused_id_cannot_change_a_committed_operation() {
    let mut paper = Paper::default();
    let mut event = Event::new(
        0,
        Change::Draw {
            points: vec![Point(6, 7)],
        },
    );
    paper.apply(event.clone()).unwrap();
    event.change = Change::Draw {
        points: vec![Point(22, 9)],
    };
    assert_eq!(paper.apply(event), Err(Rejection::IdConflict));
    assert_eq!(paper.stroke(StrokeId(1)), Some(&[Point(6, 7)][..]));
}
