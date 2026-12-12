use inkmosphere_core::{
    document::{Document, Scope},
    paper::{Change, Event, Motion, StrokeId},
};
use inkmosphere_mobile::{
    Journal,
    Phase::{self, *},
    Point, Pointer, Surface, Tool,
};
use std::{fs, io::Write, path::Path};

fn finger(id: u64, x: f32, y: f32) -> Pointer {
    Pointer {
        id,
        tool: Tool::Finger,
        at: [x, y],
    }
}

fn fingers(y: f32) -> [Pointer; 3] {
    [finger(13, 40., y), finger(7, 130., y), finger(25, 220., y)]
}

fn quiet(s: &mut Surface, phase: Phase, time: u64, pointers: &[Pointer]) {
    assert!(s.input(phase, time, pointers).unwrap().is_none());
}

fn marked(path: &Path) -> Surface {
    let mut s = Surface::open(path).unwrap();
    quiet(&mut s, Down(1), 0, &[finger(1, 24., 28.)]);
    quiet(&mut s, Move, 16, &[finger(1, 94., 90.)]);
    assert_eq!(s.ink(), [Point(24, 28), Point(94, 90)]);
    assert!(s.share().unwrap().is_none());
    quiet(&mut s, Up(1), 2_000, &[finger(1, 203., 60.)]);
    s
}

fn swipe(s: &mut Surface, start: u64, end_y: f32) -> Option<Document> {
    let a = fingers(350.);
    for i in 0..3 {
        quiet(s, Down(a[i].id), start + 30 * i as u64, &a[..=i]);
    }
    let [a, b, c] = fingers(end_y);
    quiet(s, Move, start + 180, &[c, b, a]);
    quiet(s, Up(b.id), start + 200, &[a, c, b]);
    quiet(s, Up(a.id), start + 230, &[c, a]);
    s.input(Up(c.id), start + 260, &[c]).unwrap()
}

#[test]
fn draw_pan_past_the_edge_share_once_and_reopen() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("drawing.paper");
    let mut s = marked(&path);
    let original = fs::read(&path).unwrap();
    let [a, b, _] = fingers(320.);
    quiet(&mut s, Down(13), 2100, &[a]);
    quiet(&mut s, Down(7), 2116, &[a, b]);
    let (a, b) = (finger(13, 780., 310.), finger(7, 870., 310.));
    quiet(&mut s, Move, 2180, &[b, a]);
    quiet(&mut s, Up(13), 2200, &[a, b]);
    quiet(&mut s, Move, 2240, &[b]);
    quiet(&mut s, Up(7), 2300, &[b]);
    assert_eq!(s.camera().screen(Point(24, 28)), [764., 18.]);
    assert_eq!(s.camera().scale(), 1.);
    assert_eq!(fs::read(&path).unwrap(), original);
    quiet(&mut s, Down(6), 2500, &[finger(6, 150., 80.)]);
    quiet(&mut s, Up(6), 2520, &[finger(6, 190., 95.)]);
    assert_eq!(
        s.paper().stroke(StrokeId(2)).unwrap(),
        [Point(-590, 90), Point(-550, 105)]
    );
    let disk = fs::read(&path).unwrap();
    let sent = swipe(&mut s, 3000, 215.).unwrap();
    assert!(matches!(sent.scope, Scope::Sheet));
    assert_eq!(sent.revision, 2);
    assert_eq!(sent.strokes.len(), 2);
    assert_eq!(sent.size, [829, 113]);
    assert_eq!(sent.strokes[1].points[0], Point(18, 80));
    quiet(&mut s, Up(25), 3280, &[fingers(215.)[2]]);
    assert_eq!(fs::read(&path).unwrap(), disk);
    assert_eq!(s.camera().screen(Point(24, 28)), [764., 18.]);
    drop(s);
    let mut reopened = Surface::open(&path).unwrap();
    reopened.fit([360., 640.]);
    let after = reopened.share().unwrap().unwrap();
    assert_eq!(
        serde_json::to_vec(&sent).unwrap(),
        serde_json::to_vec(&after).unwrap()
    );
    assert!(after.render().unwrap().data() == sent.render().unwrap().data());
    for (_, line) in reopened.paper().strokes() {
        for &p in line {
            let [x, y] = reopened.camera().screen(p);
            assert!((0.0..360.).contains(&x) && (0.0..640.).contains(&y));
        }
    }
}

#[test]
fn pauses_short_slides_and_interrupted_swipes_never_send() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("gestures.paper");
    let mut blank = Surface::open(&path).unwrap();
    assert!(swipe(&mut blank, 10, 180.).is_none());
    drop(blank);
    let mut s = marked(&path);
    let original = fs::read(&path).unwrap();
    for (i, y) in [271., 300., 350., 500.].into_iter().enumerate() {
        assert!(swipe(&mut s, 3000 + i as u64 * 500, y).is_none());
    }
    let [a, b, c] = fingers(350.);
    let end = fingers(160.);
    for (case, t) in (0..9).zip((6000..).step_by(3000)) {
        quiet(&mut s, Down(13), t, &[a]);
        quiet(&mut s, Down(7), t + 25, &[a, b]);
        if case == 0 {
            quiet(&mut s, Move, t + 35, &fingers(313.)[..2]);
        }
        let mut group = [a, b, c];
        if case == 1 {
            group[2].tool = Tool::Stylus;
        }
        let t = if case == 2 { t + 450 } else { t + 64 };
        quiet(&mut s, Down(25), t, &group);
        if case == 3 {
            quiet(&mut s, Cancel, t + 1, &[]);
        }
        if case == 4 {
            quiet(&mut s, Down(22), t + 4, &[a, b, c, finger(22, 40., 40.)]);
        }
        if case == 5 {
            quiet(&mut s, Move, t + 4, &[a, b, finger(25, 280., 350.)]);
        }
        if case == 6 {
            quiet(&mut s, Move, t + 4, &[b, b, c]);
        }
        let t = if case == 7 { t + 1700 } else { t + 42 };
        quiet(&mut s, Move, t, &end);
        let mut e = end;
        if case == 8 {
            e[2] = c;
        }
        quiet(&mut s, Up(25), t + 13, &e);
        quiet(&mut s, Up(7), t + 30, &e[..2]);
        quiet(&mut s, Up(13), t + 60, &e[..1]);
        assert_eq!(fs::read(&path).unwrap(), original, "case {case}");
    }
    assert!(swipe(&mut s, 40000, 165.).is_some());
}

#[test]
fn canceled_ink_and_a_palm_do_not_contaminate_the_stylus() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("pen.paper");
    let mut s = Surface::open(&path).unwrap();
    let palm = finger(3, 90., 120.);
    let pen = Pointer {
        tool: Tool::Stylus,
        ..finger(5, 150., 110.)
    };
    quiet(&mut s, Down(3), 0, &[palm]);
    quiet(&mut s, Cancel, 30, &[]);
    quiet(&mut s, Up(3), 45, &[palm]);
    assert!(fs::read(&path).unwrap().is_empty());
    quiet(&mut s, Down(3), 100, &[palm]);
    quiet(&mut s, Down(5), 110, &[palm, pen]);
    let pen = Pointer {
        at: [180., 125.],
        ..pen
    };
    quiet(&mut s, Move, 130, &[pen, palm]);
    quiet(&mut s, Up(5), 140, &[pen, palm]);
    quiet(&mut s, Up(3), 150, &[palm]);
    assert_eq!(s.paper().revision(), 1);
    assert_eq!(
        s.paper().stroke(StrokeId(1)).unwrap(),
        [Point(150, 110), Point(180, 125)]
    );
}

#[test]
fn torn_tail_recovers_and_retry_after_a_lost_ack_is_idempotent() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("file.paper");
    let first = marked(&path);
    assert!(Surface::open(&path).is_err());
    drop(first);
    let keep = Event::new(1, Motion::ArrowRight.change(StrokeId(1)));
    Journal::open(&path).unwrap().commit(keep.clone()).unwrap();
    let original = fs::read(&path).unwrap();
    fs::OpenOptions::new()
        .append(true)
        .open(&path)
        .unwrap()
        .write_all(b"2389\t{\"id\"")
        .unwrap();
    let mut recovered = Journal::open(&path).unwrap();
    assert_eq!(recovered.commit(keep.clone()).unwrap(), 2);
    assert_eq!(fs::read(&path).unwrap(), original);
    recovered
        .commit(Event::new(2, Change::Undo { animation: 2 }))
        .unwrap();
    let undone = fs::read(&path).unwrap();
    assert_eq!(recovered.commit(keep).unwrap(), 2);
    assert_eq!(fs::read(&path).unwrap(), undone);
    assert!(recovered.paper().animation().is_none());
}

#[test]
fn damaged_complete_records_and_other_files_are_never_truncated() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("damaged.paper");
    for contents in [
        &b"private ink"[..],
        b"Digital Paper 1\t9\t{}\nunfinished",
        b"Digital Paper 1\t2745614147\t{}\n",
    ] {
        fs::write(&path, contents).unwrap();
        assert!(Journal::open(&path).is_err());
        assert_eq!(fs::read(&path).unwrap(), contents);
    }
}

#[hegel::test]
fn interrupted_mobile_saves_match_an_uninterrupted_history(tc: hegel::TestCase) {
    use hegel::generators as gs;
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("restore.paper");
    let coordinate = || {
        gs::integers::<i32>()
            .min_value(-3_999_000)
            .max_value(3_999_000)
    };
    let x = tc.draw(coordinate());
    let y = tc.draw(coordinate());
    let draw = |dx| Change::Draw {
        points: vec![Point(x + dx, y), Point(x + dx + 150, y + 50)],
    };
    let id = StrokeId(if tc.draw(gs::booleans()) { 1 } else { 2 });
    let motion = if tc.draw(gs::booleans()) {
        Motion::ArrowRight
    } else {
        Motion::Reveal
    };
    let events: Vec<_> = [
        draw(0),
        draw(250),
        motion.change(id),
        Change::Undo { animation: 3 },
        Change::Redo { edit: 3 },
        Change::Erase { stroke_id: id },
        Change::UndoInk { edit: 6 },
    ]
    .into_iter()
    .enumerate()
    .map(|(i, change)| Event {
        id: format!("edit-{i}"),
        base: i as u32,
        change,
    })
    .collect();
    let mut saved = Journal::open(&path).unwrap();
    for event in &events {
        saved.commit(event.clone()).unwrap();
    }
    let bytes = fs::read(&path).unwrap();
    let original = serde_json::to_value(Document::capture(saved.paper(), None).unwrap()).unwrap();
    drop(saved);
    let header = b"Digital Paper 1\t".len();
    let cut = tc.draw(
        gs::integers::<usize>()
            .min_value(header)
            .max_value(bytes.len()),
    );
    fs::write(&path, &bytes[..cut]).unwrap();
    let mut journal = Journal::open(&path).unwrap();
    assert_eq!(
        journal.paper().revision() as usize,
        bytes[..cut].iter().filter(|&&b| b == b'\n').count()
    );
    for event in events.iter().chain(events.iter().rev()) {
        assert_eq!(journal.commit(event.clone()).unwrap(), event.base + 1);
    }
    let mut rebased = events[0].clone();
    rebased.base = journal.paper().revision();
    assert!(journal.commit(rebased).is_err());
    assert_eq!(fs::read(&path).unwrap(), bytes);
    assert_eq!(
        serde_json::to_value(Document::capture(journal.paper(), None).unwrap()).unwrap(),
        original
    );
    assert_eq!(journal.paper().animation().unwrap().target, id);
}

#[hegel::test]
fn sharing_requires_all_three_fingers_to_finish_the_swipe(tc: hegel::TestCase) {
    use hegel::generators::integers;
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("sequence.paper");
    let mut s = marked(&path);
    let original = fs::read(&path).unwrap();
    let join = tc.draw(integers::<u64>().min_value(20).max_value(300));
    let duration = tc.draw(integers::<u64>().min_value(360).max_value(1500));
    let rise = tc.draw(integers::<u32>().min_value(0).max_value(144));
    let drift = tc.draw(integers::<i32>().min_value(-65).max_value(65));
    let first = tc.draw(integers::<usize>().min_value(0).max_value(2));
    let a = fingers(350.);
    quiet(&mut s, Down(13), 3000, &a[..1]);
    quiet(&mut s, Down(7), 3010, &a[..2]);
    quiet(&mut s, Down(25), 3000 + join, &a);
    let mut moved = fingers(210.);
    moved[1].at = [130. + drift as f32, 350. - rise as f32];
    moved.rotate_left(first);
    quiet(&mut s, Move, 3000 + join + 5, &moved);
    quiet(&mut s, Up(moved[2].id), 3000 + duration - 20, &moved);
    quiet(&mut s, Up(moved[1].id), 3000 + duration - 10, &moved[..2]);
    let reply = s
        .input(Up(moved[0].id), 3000 + duration, &moved[..1])
        .unwrap();
    assert_eq!(
        reply.is_some(),
        join <= 220 && duration <= 1200 && rise >= 80 && drift.abs() <= 44
    );
    assert_eq!(fs::read(&path).unwrap(), original);
}

#[test]
fn erased_empty_page_stays_private_and_recovers_on_another_open() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("corrected.paper");
    let mut s = marked(&path);
    let original = s.share().unwrap().unwrap().render().unwrap();
    let eraser = Pointer {
        tool: Tool::Eraser,
        ..finger(2, 94., 90.)
    };
    quiet(&mut s, Down(2), 3000, &[eraser]);
    assert!(s.ink().is_empty());
    quiet(&mut s, Cancel, 3010, &[]);
    quiet(&mut s, Up(2), 3020, &[eraser]);
    assert_eq!(s.paper().revision(), 1);
    quiet(&mut s, Down(2), 3100, &[eraser]);
    quiet(&mut s, Up(2), 3130, &[eraser]);
    assert_eq!(s.paper().revision(), 2);
    assert!(s.share().unwrap().is_none());
    assert!(swipe(&mut s, 3200, 220.).is_none());
    drop(s);

    let erased = fs::read(&path).unwrap();
    let mut journal = Journal::open(&path).unwrap();
    let undo = Event::new(2, journal.paper().undo().unwrap());
    assert_eq!(journal.commit(undo.clone()).unwrap(), 3);
    drop(journal);
    let mut journal = Journal::open(&path).unwrap();
    assert_eq!(journal.commit(undo).unwrap(), 3);
    let recovered = Document::capture(journal.paper(), None)
        .unwrap()
        .render()
        .unwrap();
    assert!(recovered.data() == original.data());
    let redo = Event::new(3, journal.paper().redo().unwrap());
    assert_eq!(journal.commit(redo.clone()).unwrap(), 4);
    drop(journal);
    let mut journal = Journal::open(&path).unwrap();
    assert_eq!(journal.commit(redo).unwrap(), 4);
    assert!(journal.paper().strokes().next().is_none());
    let saved = fs::read(&path).unwrap();
    assert!(saved.starts_with(&erased));
    assert_eq!(saved.iter().filter(|&&b| b == b'\n').count(), 4);
}
