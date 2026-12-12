use inkmosphere_core::{
    contact::{Contacts, Tool},
    document::{Document, Region},
    interaction::{Camera, Intent},
    paper::{Change, Event, Paper, Point},
};

#[test]
fn a_stylus_displaces_accidental_fingers_and_only_commits_its_own_path() {
    let mut camera = Camera::default();
    camera.pan([1000., 1000.]);
    let mut input = Contacts::default();
    input.begin(3, Tool::Finger, [500., 120.], &camera);
    input.begin(1, Tool::Stylus, [100., 200.], &camera);
    input.begin(9, Tool::Finger, [100., 100.], &camera);
    assert!(input.moved(3, [300., 80.], &camera).is_none());
    assert!(input.moved(1, [200., 210.], &camera).is_none());
    assert!(input.end(9, [168., 50.], &camera).is_none());
    let Some(Intent::Stroke(ink)) = input.end(1, [250., 220.], &camera) else {
        panic!("the pen must produce exactly one stroke")
    };
    assert_eq!(
        ink,
        [Point(-900, -800), Point(-800, -790), Point(-750, -780)]
    );
    assert!(input.end(3, [300., 80.], &camera).is_none());
    assert!(!input.active());
    let mut paper = Paper::default();
    paper
        .apply(Event::new(0, Change::Draw { points: ink }))
        .unwrap();
    let shared = Document::capture(&paper, None).unwrap();
    assert_eq!(shared.size, [186, 56]);
    assert_eq!(shared.render().unwrap().width(), 372);
}

#[test]
fn interrupted_contacts_cannot_create_a_stroke_on_lift() {
    let camera = Camera::default();
    let mut input = Contacts::default();
    let p = [200., 120.];
    for tool in [Tool::Finger, Tool::Stylus] {
        input.begin(8, tool, p, &camera);
        input.cancel();
        assert!(input.moved(8, p, &camera).is_none());
        assert!(input.end(8, p, &camera).is_none());
        assert!(input.ink().is_empty());
    }
}

#[test]
fn a_pinch_anchors_the_ink_and_lifting_either_finger_cannot_send() {
    for (first, last) in [(0, 1), (1, 0)] {
        let mut camera = Camera::default();
        let mut input = Contacts::default();
        input.begin(0, Tool::Finger, [100., 125.], &camera);
        input.begin(1, Tool::Finger, [200., 125.], &camera);
        assert!(input.ink().is_empty());
        let Some(Intent::Pinch { from, to, factor }) = input.moved(1, [300., 125.], &camera) else {
            panic!("two contacts should change the view only")
        };
        camera.pinch(from, to, factor);
        assert_eq!(camera.world([300., 125.]), Point(200, 125));
        assert_eq!(camera.world([100., 125.]), Point(100, 125));
        assert!(input.end(first, [300., 125.], &camera).is_none());
        assert!(input.moved(last, [555., 126.], &camera).is_none());
        assert!(input.end(last, [555., 126.], &camera).is_none());
    }
}

#[test]
fn fitting_a_large_sheet_does_not_move_the_zoom_anchor() {
    let mut paper = Paper::default();
    let a = Point(-3_999_999, 3_999_999);
    let b = Point(3_999_998, -3_999_998);
    paper
        .apply(Event::new(0, Change::Draw { points: vec![a, b] }))
        .unwrap();
    let mut camera = Camera::default();
    camera.fit(&paper, [390., 844.]);
    for p in [a, b] {
        let [x, y] = camera.screen(p);
        assert!((0.0..390.).contains(&x) && (0.0..844.).contains(&y));
    }
    let center = [195., 422.];
    let original = camera.world(center);
    for _ in 0..50 {
        camera.zoom(center, 1.4);
    }
    assert_eq!(camera.world(center), original);
    assert!(Region::new(Point(i32::MIN, 0), Point(i32::MAX, 40)).is_none());
}
