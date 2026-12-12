use digital_paper::{
    document::{Document, Region},
    paper::{Change, Event, Motion, Paper, Point, StrokeId},
};
use hegel::{TestCase, generators as gs};
use inkmosphere_core::arrow::Arrow;

#[hegel::test]
fn tip_advances_right_and_follows_the_same_curve_in_either_pen_direction(tc: TestCase) {
    let origin = tc.draw(gs::integers::<i32>().min_value(-500_000).max_value(500_000));
    let width = tc.draw(gs::integers::<i32>().min_value(20).max_value(2000));
    let y = || tc.draw(gs::integers::<i32>().min_value(-4000).max_value(4000));
    let ink = [
        Point(origin, y()),
        Point(origin + width / 2, y()),
        Point(origin + width, y()),
    ];
    let mut reverse = ink;
    reverse.reverse();
    let mut last = origin as f32;
    for step in 0..=20 {
        let t = step as f32 / 20.;
        let pose = Arrow::at(&ink, t).unwrap();
        assert_eq!(Arrow::at(&reverse, t), Some(pose));
        let [x, y] = pose.tip;
        assert!(x > last && x <= (origin + width) as f32);
        assert!(pose.upper[0] < x && pose.lower[0] < x);
        assert!(pose.upper[1] < y && pose.lower[1] > y);
        last = x;
    }
    assert_eq!(last, (origin + width) as f32);
    assert_eq!(Arrow::at(&ink, 1.), Arrow::at(&ink, 2.));
}

#[test]
fn the_tip_stays_on_the_curve_including_a_fold_or_vertical_segment() {
    let ink = [
        Point(0, 10),
        Point(100, 80),
        Point(100, 60),
        Point(60, 20),
        Point(200, 100),
    ];
    for step in 0..=90 {
        let [x, y] = Arrow::at(&ink, step as f32 / 90.).unwrap().tip;
        let expected = if x <= 100. {
            10. + x * 0.7
        } else {
            20. + (x - 60.) * 80. / 140.
        };
        assert!((expected - y).abs() < 0.0001);
    }
    assert!(Arrow::at(&[Point(1, 2), Point(1, 3)], 0.5).is_none());
    assert!(Arrow::at(&[], 0.5).is_none());
}

#[test]
fn only_a_kept_arrow_enters_the_snapshot_and_the_wings_obey_cropping() {
    let mut paper = Paper::default();
    let line = vec![Point(-20, 100), Point(-260, 100)];
    let id = StrokeId(1);
    paper
        .apply(Event::new(
            0,
            Change::Draw {
                points: line.clone(),
            },
        ))
        .unwrap();
    let original = Document::capture(&paper, None).unwrap().render().unwrap();
    let keep = Event::new(1, Motion::ArrowRight.change(id));
    paper.apply(keep.clone()).unwrap();
    assert_eq!(paper.apply(keep.clone()), Ok(2));
    assert_eq!(paper.animation().unwrap().motion, Motion::ArrowRight);
    assert_eq!(paper.strokes().count(), 1);
    assert_eq!(paper.stroke(id), Some(line.as_slice()));
    let full = Document::capture(&paper, None).unwrap();
    assert_eq!(full.strokes.len(), 2);
    assert!(full.strokes.iter().all(|p| p.id == id));
    let tip = full.strokes[1].points[1];
    assert_eq!(tip, full.strokes[0].points[0]);
    assert!(full.strokes[1].points[0].0 < tip.0 && full.strokes[1].points[2].0 < tip.0);
    let shaft = Region::new(Point(-250, 80), Point(-60, 120));
    let crop = Document::capture(&paper, shaft).unwrap();
    assert_eq!(crop.strokes.len(), 1);
    assert_eq!(crop.strokes[0].points, [Point(190, 20), Point(0, 20)]);
    let corner = Region::new(Point(-31, 90), Point(-10, 110));
    let clipped = Document::capture(&paper, corner).unwrap();
    assert_eq!(clipped.strokes.len(), 2);
    assert!(
        clipped.strokes[1]
            .points
            .iter()
            .all(|p| (0..=21).contains(&p.0) && (0..=20).contains(&p.1))
    );
    paper
        .apply(Event::new(2, Change::Undo { animation: 2 }))
        .unwrap();
    paper.apply(keep).unwrap();
    let undone = Document::capture(&paper, None).unwrap();
    assert_eq!(undone.strokes.len(), 1);
    assert_eq!(original.data(), undone.render().unwrap().data());
}

#[test]
fn an_existing_hand_drawn_arrow_does_not_grow_a_second_head() {
    let mut stroke = [
        Point(203, 225),
        Point(570, 190),
        Point(717, 203),
        Point(744, 207),
        Point(724, 191),
        Point(714, 186),
        Point(725, 194),
        Point(743, 207),
        Point(719, 218),
        Point(710, 226),
    ];
    for _ in 0..2 {
        let mut paper = Paper::default();
        paper
            .apply(Event::new(
                0,
                Change::Draw {
                    points: stroke.to_vec(),
                },
            ))
            .unwrap();
        let before = Document::capture(&paper, None).unwrap().render().unwrap();
        paper
            .apply(Event::new(1, Motion::ArrowRight.change(StrokeId(1))))
            .unwrap();
        let after = Document::capture(&paper, None).unwrap();
        assert_eq!(after.strokes.len(), 1);
        assert!(before.data() == after.render().unwrap().data());
        stroke.reverse();
    }
}

#[test]
fn head_reuse_requires_two_opposite_wings_and_a_return_to_the_tip() {
    use inkmosphere_core::arrow::drawn_arrow;
    let mut ink = [
        Point(0, 30),
        Point(90, 30),
        Point(70, 20),
        Point(90, 30),
        Point(70, 42),
    ];
    let found = drawn_arrow(&ink).unwrap();
    assert_eq!(found.shaft, &ink[..2]);
    assert_eq!(found.head, &ink[1..]);
    assert_eq!(found.pivot, ink[1]);
    ink.reverse();
    let reverse = drawn_arrow(&ink).unwrap();
    assert_eq!(reverse.shaft, &ink[3..]);
    assert_eq!(reverse.head, &ink[..4]);
    ink.reverse();
    ink[3] = Point(85, 32);
    assert!(drawn_arrow(&ink).is_none());
    ink[3] = Point(90, 30);
    ink[4] = Point(70, 24);
    assert!(drawn_arrow(&ink).is_none());
    ink[4] = Point(28, 48);
    assert!(drawn_arrow(&ink).is_none());
}
