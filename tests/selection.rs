use digital_paper::paper::{Change, Event, Paper, Point, StrokeId};
use digital_paper::selection::{Gesture, interpret};
use hegel::{TestCase, generators as gs};

fn ink(paper: &mut Paper, points: Vec<Point>) {
    paper
        .apply(Event::new(paper.revision(), Change::Draw { points }))
        .unwrap();
}

fn circle(bottom: i32) -> Vec<Point> {
    vec![
        Point(10, 10),
        Point(250, 10),
        Point(250, bottom),
        Point(10, bottom),
        Point(10, 10),
    ]
}

#[hegel::test]
fn selected_id_is_independent_of_drawing_direction(tc: TestCase) {
    let mut paper = Paper::default();
    let top = tc.draw(gs::booleans());
    let mut points = vec![Point(28, 60), Point(130, 45), Point(228, 62)];
    if tc.draw(gs::booleans()) {
        points.reverse();
    }
    let other = vec![Point(35, 190), Point(239, 208)];
    for stroke in if top {
        [points, other]
    } else {
        [other, points]
    } {
        ink(&mut paper, stroke);
    }
    let mut polygon = circle(tc.draw(gs::integers::<i32>().min_value(85).max_value(175)));
    if tc.draw(gs::booleans()) {
        polygon.reverse();
    }
    let Gesture::Selected(draft) = interpret(&paper, &polygon) else {
        panic!("expected one line")
    };
    assert_eq!(draft.target, StrokeId(if top { 1 } else { 2 }));
    assert!(draft.capture(&paper).is_err(), "No instruction yet");
    assert!(matches!(
        interpret(&paper, &circle(235)),
        Gesture::Unclear(_)
    ));
}

#[test]
fn crossing_stroke_with_both_endpoints_outside_is_ambiguous() {
    let mut paper = Paper::default();
    ink(&mut paper, vec![Point(20, 40), Point(240, 40)]);
    ink(&mut paper, vec![Point(2, 68), Point(260, 68)]);
    assert!(matches!(
        interpret(&paper, &circle(100)),
        Gesture::Unclear(_)
    ));
}

#[test]
fn crop_redraws_only_the_chosen_line_even_when_other_ink_is_inside_the_bounds() {
    use base64::{Engine, engine::general_purpose::STANDARD};
    let render = |height| {
        let mut paper = Paper::default();
        ink(&mut paper, vec![Point(25, 50), Point(240, 40)]);
        ink(&mut paper, vec![Point(15, height), Point(60, height)]);
        let Gesture::Selected(mut draft) = interpret(&paper, &circle(80)) else {
            panic!()
        };
        assert!(draft.render(&paper).is_err(), "No note yet");
        draft.note.push(vec![Point(12, 250), Point(80, 230)]);
        let crop = draft.capture(&paper).unwrap();
        assert_eq!(
            draft.render(&paper).unwrap().encode_png().unwrap(),
            STANDARD.decode(&crop.png).unwrap()
        );
        assert_eq!(crop.stroke_ids, [StrokeId(1)]);
        ink(&mut paper, vec![Point(60, 300)]);
        assert!(draft.capture(&paper).is_err());
        assert!(draft.render(&paper).is_err());
        crop.png
    };
    assert_eq!(render(100), render(190));
}
