#[path = "support/cli.rs"]
mod cli;
#[path = "support/hand.rs"]
mod hand;

use base64::{Engine, engine::general_purpose::STANDARD};
use digital_paper::{
    agent::Mode,
    paper::StrokeId,
    sheet::Sheet,
    ui::{App, Input, Message, SIZE, Trigger},
};
use iced::{
    Event, Point, Settings, Theme, keyboard, mouse,
    time::{Duration, Instant},
    touch,
};
use iced_test::Simulator;
use serde_json::{Value, json};
use std::{
    fs,
    io::Write,
    path::{Path, PathBuf},
    process::{Command, Stdio},
};
use tiny_skia::Pixmap;

const BINARY: &str = env!("CARGO_BIN_EXE_digital-paper");

fn ui(app: &App) -> Simulator<'_, Input> {
    Simulator::with_size(Settings::default(), SIZE, app.canvas())
}

fn stroke(app: &mut App, points: &[Point]) {
    let mut sim = ui(app);
    sim.point_at(points[0]);
    sim.simulate([Event::Mouse(mouse::Event::ButtonPressed(
        mouse::Button::Left,
    ))]);
    for &position in &points[1..] {
        sim.point_at(position);
        sim.simulate([Event::Mouse(mouse::Event::CursorMoved { position })]);
    }
    sim.simulate([Event::Mouse(mouse::Event::ButtonReleased(
        mouse::Button::Left,
    ))]);
    let messages: Vec<_> = sim.into_messages().collect();
    assert_eq!(messages.len(), 1);
    for m in messages {
        let _ = app.handle(m);
    }
}

fn key_event(key: keyboard::Key, mods: keyboard::Modifiers) -> Event {
    let mut press = iced_test::simulator::press_key(key, None);
    if let Event::Keyboard(keyboard::Event::KeyPressed { modifiers, .. }) = &mut press {
        *modifiers = mods;
    }
    press
}

fn command_down() -> Event {
    use keyboard::key::Named;
    let command = if cfg!(target_os = "macos") {
        Named::Super
    } else {
        Named::Control
    };
    key_event(keyboard::Key::Named(command), keyboard::Modifiers::COMMAND)
}

fn key(app: &mut App, key: keyboard::Key, mods: keyboard::Modifiers) {
    let mut sim = ui(app);
    if mods.command() {
        sim.simulate([command_down()]);
    }
    sim.simulate([key_event(key, mods)]);
    let messages: Vec<_> = sim.into_messages().collect();
    assert_eq!(messages.len(), 1);
    for message in messages {
        let _ = app.handle(message);
    }
}

#[test]
fn a_shortcut_held_in_another_window_cannot_share_or_keep_on_focus() {
    use keyboard::{Key, Modifiers, key::Named};
    let dir = tempfile::tempdir().unwrap();
    let app = App::open(&dir.path().join("focus.paper"), Mode::Chat).unwrap();
    let mut sim = ui(&app);
    let enter = || key_event(Key::Named(Named::Enter), Modifiers::COMMAND);
    let copy = || {
        key_event(
            Key::Character("c".into()),
            Modifiers::COMMAND | Modifiers::SHIFT,
        )
    };
    sim.simulate([
        command_down(),
        Event::Window(iced::window::Event::Unfocused),
        Event::Window(iced::window::Event::Focused),
        Event::Keyboard(keyboard::Event::ModifiersChanged(Modifiers::COMMAND)),
        // X11 can mark the first auto-repeat in a new window as a fresh press.
        enter(),
        copy(),
        key_event(Key::Character("k".into()), Modifiers::COMMAND),
        Event::Keyboard(keyboard::Event::ModifiersChanged(Modifiers::empty())),
        command_down(),
        enter(),
        copy(),
    ]);
    let messages: Vec<_> = sim.into_messages().collect();
    assert!(matches!(
        messages.as_slice(),
        [
            Input::Paper(Message::Send),
            Input::Paper(Message::CopyImage)
        ]
    ));
}

fn letter(app: &mut App, c: &'static str) {
    key(
        app,
        keyboard::Key::Character(c.into()),
        keyboard::Modifiers::empty(),
    )
}

fn send(app: &mut App) {
    key(
        app,
        keyboard::Key::Named(keyboard::key::Named::Enter),
        keyboard::Modifiers::CTRL,
    )
}

fn keep(app: &mut App) {
    key(
        app,
        keyboard::Key::Character("k".into()),
        keyboard::Modifiers::CTRL,
    )
}

fn cancel(app: &mut App) {
    key(
        app,
        keyboard::Key::Named(keyboard::key::Named::Escape),
        keyboard::Modifiers::empty(),
    )
}

fn frame(app: &App, dir: &Path, name: &str) -> Pixmap {
    let snapshot = ui(app).snapshot(&Theme::Light).unwrap();
    assert!(snapshot.matches_image(dir.join(name)).unwrap());
    Pixmap::load_png(dir.join(format!("{name}-tiny-skia.png"))).unwrap()
}

fn draw_lines(app: &mut App) {
    let upper: Vec<_> = (0..=125)
        .rev()
        .map(|i| {
            let t = i as f32 / 125.;
            Point::new(
                214. + 522. * t,
                215. + 17. * (t * 7.0).sin() - 10. * t + 1.3 * (t * 29.).sin(),
            )
        })
        .collect();
    let lower: Vec<_> = (0..=120)
        .map(|i| {
            let t = i as f32 / 120.;
            Point::new(226. + 554. * t, 576. - 35. * t + 12. * (t * 10.).cos())
        })
        .collect();
    stroke(app, &upper);
    stroke(app, &lower);
}

fn ellipse(x: f32, y: f32, rx: f32, ry: f32) -> Vec<Point> {
    (0..=112)
        .map(|i| {
            let a = std::f32::consts::TAU * (i as f32) / 112.;
            Point::new(
                x + rx * a.cos() + 2.0 * (a * 7.).sin(),
                y + ry * a.sin() + 2.3 * (a * 4.0).cos(),
            )
        })
        .collect()
}

fn selection(app: &mut App) {
    letter(app, "l");
    stroke(app, &ellipse(478., 214., 316., 72.));
    assert!(ui(app).find("Send").is_err());
    for path in hand::request() {
        stroke(app, &path);
    }
}

fn deterministic_proposal(dir: &Path, id: u32, action: &str) {
    propose_over_stdio(Command::new(BINARY).arg("mcp").arg(dir), id, action);
}

fn propose_over_stdio(server: &mut Command, id: u32, action: &str) {
    let mut child = server
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    for request in [
        json!({"id":1,"jsonrpc":"2.0","method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"test","version":"1"}}}),
        json!({"jsonrpc":"2.0","method":"notifications/initialized"}),
        json!({"id":2,"jsonrpc":"2.0","method":"tools/call","params":{"name":"read_selection","arguments":{}}}),
        json!({"id":3,"jsonrpc":"2.0","method":"tools/call","params":{"name":"propose_edit","arguments":{"revision":2,"stroke_id":id,"action":action}}}),
    ] {
        writeln!(child.stdin.as_mut().unwrap(), "{request}").unwrap();
    }
    let output = child.wait_with_output().unwrap();
    assert!(output.status.success());
    let replies: Vec<Value> = String::from_utf8(output.stdout)
        .unwrap()
        .lines()
        .map(|s| serde_json::from_str(s).unwrap())
        .collect();
    assert_eq!(
        replies[1]["result"]["structuredContent"],
        json!({"stroke_ids":[id],"revision":2})
    );
    let image = &replies[1]["result"]["content"][1];
    assert_eq!(image["mimeType"], "image/png");
    let png = STANDARD.decode(image["data"].as_str().unwrap()).unwrap();
    assert!(Pixmap::decode_png(&png).is_ok());
    assert_eq!(replies[2]["result"]["isError"], false);
}

fn directory(parent: &Path) -> PathBuf {
    let paths: Vec<_> = fs::read_dir(parent)
        .unwrap()
        .map(|e| e.unwrap().path())
        .collect();
    assert_eq!(paths.len(), 1);
    paths[0].clone()
}

fn wait_for_reply(app: &mut App) {
    let start = Instant::now();
    while app.waiting() {
        assert!(start.elapsed() < Duration::from_secs(185));
        app.update(Message::Tick(Instant::now()));
        std::thread::sleep(Duration::from_millis(50));
    }
}

fn deliver(app: &mut App) {
    wait_for_reply(app);
    if !app.previewing() {
        if let Some(dir) = std::env::var_os("PAPER_EVIDENCE") {
            frame(app, Path::new(&dir), "04-no-preview");
        }
        panic!("The agent did not propose an animation");
    }
}

#[derive(Clone, Copy, PartialEq)]
enum Driver {
    Fixture,
    CliRetry,
    Handoff,
    Codex,
}

fn exercise(driver: Driver) {
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("canvas.paper");
    let root = temp.path().join("requests");
    fs::create_dir(&root).unwrap();
    let frames = std::env::var_os("PAPER_EVIDENCE")
        .map(PathBuf::from)
        .unwrap_or_else(|| temp.path().join("frames"));
    let frames = if driver == Driver::CliRetry {
        frames.join("cli-retry")
    } else {
        frames
    };
    let mode = match driver {
        Driver::Codex | Driver::CliRetry => Mode::Codex(BINARY.into()),
        _ => Mode::Handoff(root.clone()),
    };
    let mut app = App::open(&path, mode).unwrap();
    let blank = frame(&app, &frames, "00-blank");
    assert!(
        blank
            .pixels()
            .iter()
            .all(|pixel| *pixel == blank.pixels()[0])
    );
    draw_lines(&mut app);
    let original = frame(&app, &frames, "01-ink");
    let before = fs::read(&path).unwrap();
    assert_eq!(before.iter().filter(|&&b| b == b'\n').count(), 2);
    selection(&mut app);
    let draft = frame(&app, &frames, "02-request");
    assert_eq!(fs::read_dir(&root).unwrap().count(), 0);
    send(&mut app);
    if driver == Driver::CliRetry {
        for name in ["02-missing", "02-failed", "02-no-proposal"] {
            wait_for_reply(&mut app);
            let failed = frame(&app, &frames, name);
            assert!(!app.previewing());
            assert_eq!(fs::read(&path).unwrap(), before);
            assert!(draft.data() == failed.data(), "Draft changed");
            cli::assert_request_removed();
            if name == "02-missing" {
                cli::install();
            }
            send(&mut app);
        }
    }
    frame(&app, &frames, "03-sent");
    if driver == Driver::Fixture {
        deterministic_proposal(&directory(&root), 1, "animate_left_to_right");
    }
    deliver(&mut app);
    if driver == Driver::CliRetry {
        cli::assert_request_removed();
    }
    let now = Instant::now();
    app.update(Message::Tick(now + Duration::from_millis(400)));
    let early = frame(&app, &frames, "04-preview");
    app.update(Message::Tick(now + Duration::from_millis(1250)));
    let late = frame(&app, &frames, "05-preview");
    assert_eq!(fs::read(&path).unwrap(), before, "Preview modified the log");
    let end_of_ink = |image: &Pixmap| {
        (380..1550)
            .rev()
            .find(|&x| (380..480).any(|y| image.pixel(x, y).unwrap().green() < 75))
            .unwrap()
    };
    println!(
        "Rightmost dark pixel at 2x scale: early {}, late {}, full {}",
        end_of_ink(&early),
        end_of_ink(&late),
        end_of_ink(&original)
    );
    assert!(end_of_ink(&early) < 850 && end_of_ink(&late) > 1050 && end_of_ink(&late) < 1400);
    keep(&mut app);
    app.update(Message::Tick(Instant::now() + Duration::from_millis(830)));
    let kept = frame(&app, &frames, "06-kept");
    assert_eq!(fs::read_to_string(&path).unwrap().lines().count(), 3);
    assert_eq!(fs::read_dir(&root).unwrap().count(), 0);
    let lower = |p: &Pixmap| {
        p.data()[(p.width() * 1000 * 4) as usize..(p.width() * 1230 * 4) as usize].to_vec()
    };
    for stage in [&early, &late, &kept] {
        assert_eq!(lower(stage), lower(&original));
    }
    drop(app);
    let recovered = Sheet::open(&path).unwrap();
    let paper = recovered.paper();
    assert_eq!(paper.revision(), 3);
    assert_eq!(paper.animation().unwrap().target, StrokeId(1));
    drop(recovered);
    let mut app = App::open(&path, Mode::Handoff(root)).unwrap();
    key(
        &mut app,
        keyboard::Key::Character("z".into()),
        keyboard::Modifiers::CTRL,
    );
    let undone = frame(&app, &frames, "07-undone");
    assert!(
        original.data() == undone.data(),
        "Undo must recreate the original frame"
    );
    assert_eq!(fs::read_to_string(&path).unwrap().lines().count(), 4);
    println!(
        "Two saved lines. No pre-send request. Preview added no record. Keep survived restart. The other line stayed identical. Undo was pixel-exact."
    );
}

#[test]
fn canvas_with_deterministic_mcp_peer() {
    exercise(Driver::Fixture);
}

#[test]
fn a_right_arrow_moves_along_backward_ink_and_only_keep_persists_it() {
    let temp = tempfile::tempdir().unwrap();
    let page = temp.path().join("arrow.paper");
    let requests = temp.path().join("requests");
    fs::create_dir(&requests).unwrap();
    let frames = std::env::var_os("PAPER_EVIDENCE")
        .map(PathBuf::from)
        .unwrap_or_else(|| temp.path().to_path_buf())
        .join("arrow");
    let open = || App::open(&page, Mode::Handoff(requests.clone())).unwrap();
    let mut app = open();
    draw_lines(&mut app);
    let original = frame(&app, &frames, "two");
    let before = fs::read(&page).unwrap();
    selection(&mut app);
    send(&mut app);
    deterministic_proposal(&directory(&requests), 1, "animate_arrow_right");
    deliver(&mut app);
    let now = Instant::now();
    for (name, millis) in [("early", 300), ("late", 1250), ("end", 2100)] {
        app.update(Message::Tick(now + Duration::from_millis(millis)));
        let image = frame(&app, &frames, name);
        let tip = arrow_tip(&image);
        match name {
            "early" => assert!((450..850).contains(&tip), "{tip}"),
            "late" => assert!((1050..1400).contains(&tip), "{tip}"),
            _ => assert!((1468..1482).contains(&tip), "{tip}"),
        }
        let lower = (image.width() * 1000 * 4) as usize;
        assert!(image.data()[lower..] == original.data()[lower..]);
        assert_eq!(fs::read(&page).unwrap(), before);
    }
    keep(&mut app);
    let kept = fs::read_to_string(&page).unwrap();
    assert_eq!(kept.lines().count(), 3);
    assert!(kept.lines().last().unwrap().contains("animate_arrow_right"));
    drop(app);
    let mut app = open();
    app.update(Message::Tick(Instant::now() + Duration::from_millis(2100)));
    let reopened = frame(&app, &frames, "reopened");
    assert!((1468..1482).contains(&arrow_tip(&reopened)));
    assert_eq!(fs::read_to_string(&page).unwrap(), kept);
    key(
        &mut app,
        keyboard::Key::Character("z".into()),
        keyboard::Modifiers::CTRL,
    );
    assert!(frame(&app, &frames, "undo").data() == original.data());
}

// Limit the search to the selected stroke, clear of the circle and instruction.
fn arrow_tip(image: &Pixmap) -> u32 {
    let accent = |x, y| {
        let p = image.pixel(x, y).unwrap();
        p.green() > p.red().saturating_add(55) && p.red() < 50
    };
    let tip = (395..1510)
        .rev()
        .find(|&x| (366..484).any(|y| accent(x, y)))
        .expect("missing moving arrow");
    let rows = (366..484)
        .filter(|&y| (tip - 50..tip).any(|x| accent(x, y)))
        .count();
    assert!(rows >= 32, "expected arrowhead at {tip}, found {rows} rows");
    tip
}

#[test]
fn automatic_send_retries_the_same_draft() {
    cli::isolated(|| exercise(Driver::CliRetry));
}

#[test]
#[ignore = "requires a live Codex client to call the printed MCP server"]
fn canvas_with_external_client() {
    exercise(Driver::Handoff);
}

#[test]
#[ignore = "requires a signed-in Codex CLI and permission to send test ink"]
fn canvas_with_codex_cli() {
    exercise(Driver::Codex);
}

#[test]
fn ambiguity_and_cancel_never_send_or_commit() {
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("page.paper");
    let root = temp.path().join("requests");
    fs::create_dir(&root).unwrap();
    let mut app = App::open(&path, Mode::Handoff(root.clone())).unwrap();
    draw_lines(&mut app);
    let original = fs::read(&path).unwrap();
    letter(&mut app, "l");
    stroke(&mut app, &ellipse(487., 396., 450., 309.));
    send(&mut app);
    keep(&mut app);
    assert!(!app.waiting() && !app.previewing());
    assert_eq!(fs::read(&path).unwrap(), original);
    assert_eq!(fs::read_dir(&root).unwrap().count(), 0);
    cancel(&mut app);
    selection(&mut app);
    cancel(&mut app);
    assert_eq!(fs::read_dir(&root).unwrap().count(), 0);
    assert_eq!(fs::read(&path).unwrap(), original);
    selection(&mut app);
    send(&mut app);
    deterministic_proposal(&directory(&root), 1, "unclear");
    app.update(Message::Tick(Instant::now()));
    send(&mut app);
    assert!(!app.waiting() && !app.previewing());
    assert_eq!(fs::read_dir(&root).unwrap().count(), 0);
    assert_eq!(fs::read(&path).unwrap(), original);
}

#[test]
fn a_late_reply_and_a_stale_keep_cannot_replace_new_ink() {
    for preview_already_visible in [false, true] {
        let temp = tempfile::tempdir().unwrap();
        let path = temp.path().join("page.paper");
        let root = temp.path().join("requests");
        fs::create_dir(&root).unwrap();
        let mut app = App::open(&path, Mode::Handoff(root.clone())).unwrap();
        draw_lines(&mut app);
        selection(&mut app);
        send(&mut app);
        let request = directory(&root);
        deterministic_proposal(&request, 1, "animate_left_to_right");
        if preview_already_visible {
            deliver(&mut app);
        }
        stroke(&mut app, &[Point::new(30., 500.), Point::new(80., 520.)]);
        assert!(!request.exists());
        app.update(Message::Tick(Instant::now()));
        assert!(!app.previewing());
        app.update(Message::Keep);
        drop(app);
        let sheet = Sheet::open(&path).unwrap();
        assert_eq!(sheet.paper().revision(), 3);
        assert_eq!(sheet.paper().strokes().count(), 3);
        assert!(sheet.paper().animation().is_none());
    }
}

fn touch_path(app: &mut App, path: &[Point]) {
    let mut sim = ui(app);
    let id = touch::Finger(4);
    sim.simulate([Event::Touch(touch::Event::FingerPressed {
        id,
        position: path[0],
    })]);
    sim.simulate(
        path.iter()
            .skip(1)
            .map(|&position| Event::Touch(touch::Event::FingerMoved { id, position })),
    );
    sim.simulate([Event::Touch(touch::Event::FingerLifted {
        id,
        position: *path.last().unwrap(),
    })]);
    let messages: Vec<_> = sim.into_messages().collect();
    assert_eq!(messages.len(), 1);
    for m in messages {
        let _ = app.handle(m);
    }
}

#[test]
fn touch_can_choose_the_second_line_and_keyboard_undo_survives_reopen() {
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("page.paper");
    let root = temp.path().join("requests");
    fs::create_dir(&root).unwrap();
    let mut app = App::open(&path, Mode::Handoff(root.clone())).unwrap();
    draw_lines(&mut app);
    letter(&mut app, "l");
    touch_path(&mut app, &ellipse(502., 558., 340., 86.));
    assert!(ui(&app).find("Send").is_err());
    for path in hand::request() {
        touch_path(&mut app, &path);
    }
    assert_eq!(fs::read_dir(&root).unwrap().count(), 0);
    send(&mut app);
    deterministic_proposal(&directory(&root), 2, "animate_left_to_right");
    deliver(&mut app);
    keep(&mut app);
    drop(app);
    let saved = Sheet::open(&path).unwrap();
    assert_eq!(saved.paper().animation().unwrap().target, StrokeId(2));
    assert_eq!(saved.paper().strokes().count(), 2);
    drop(saved);
    let mut app = App::open(&path, Mode::Handoff(root)).unwrap();
    app.update(Message::Tick(Instant::now() + Duration::from_secs(9)));
    assert!(ui(&app).find("Undo").is_err());
    let mut sim = ui(&app);
    let mut undo = iced_test::simulator::press_key(keyboard::Key::Character("z".into()), None);
    if let Event::Keyboard(keyboard::Event::KeyPressed { modifiers, .. }) = &mut undo {
        *modifiers = keyboard::Modifiers::CTRL;
    }
    sim.simulate([command_down(), undo]);
    let messages: Vec<_> = sim.into_messages().collect();
    assert!(matches!(messages.as_slice(), [Input::Paper(Message::Undo)]));
    for message in messages {
        let _ = app.handle(message);
    }
    drop(app);
    let saved = Sheet::open(&path).unwrap();
    assert_eq!(saved.paper().revision(), 4);
    assert_eq!(saved.paper().strokes().count(), 2);
    assert!(saved.paper().animation().is_none());
}

#[test]
fn fast_handwriting_does_not_join_consecutive_letters() {
    let temp = tempfile::tempdir().unwrap();
    let app = App::open(&temp.path().join("strokes.paper"), Mode::Chat).unwrap();
    let mut sim = ui(&app);
    let moved = |x| {
        Event::Mouse(mouse::Event::CursorMoved {
            position: Point::new(x, 150.),
        })
    };
    let press = Event::Mouse(mouse::Event::ButtonPressed(mouse::Button::Left));
    let release = Event::Mouse(mouse::Event::ButtonReleased(mouse::Button::Left));
    // Iced supplies the final cursor position for the entire batch of events.
    sim.point_at(Point::new(700., 150.));
    sim.simulate([
        moved(100.),
        press.clone(),
        moved(140.),
        release.clone(),
        moved(200.),
        press,
        moved(260.),
        release,
        moved(700.),
    ]);
    let strokes: Vec<Vec<i32>> = sim
        .into_messages()
        .map(|msg| {
            let Input::Paper(Message::Stroke(points)) = msg else {
                panic!("Expected ink");
            };
            points.into_iter().map(|p| p.0).collect()
        })
        .collect();
    assert_eq!(strokes, [vec![100, 140], vec![200, 260]]);
}

#[test]
fn pen_buttons_distinguish_panning_and_voice_without_sending_on_press() {
    use mouse::{Button, Event as M, ScrollDelta};
    let temp = tempfile::tempdir().unwrap();
    let app = App::open(&temp.path().join("gestures.paper"), Mode::Chat).unwrap();
    let mut sim = ui(&app);
    let at = |x| {
        Event::Mouse(M::CursorMoved {
            position: Point::new(x, 124.),
        })
    };
    let down = |b| Event::Mouse(M::ButtonPressed(b));
    let up = |b| Event::Mouse(M::ButtonReleased(b));
    sim.simulate([
        at(80.),
        down(Button::Left),
        at(300.),
        down(Button::Right),
        up(Button::Right),
        up(Button::Left),
        down(Button::Middle),
        at(425.),
        up(Button::Middle),
        Event::Mouse(M::WheelScrolled {
            delta: ScrollDelta::Lines { x: 0., y: 1. },
        }),
        down(Button::Right),
        at(700.),
        up(Button::Right),
        down(Button::Right),
        Event::Window(iced::window::Event::Unfocused),
        up(Button::Right),
        at(195.),
        down(Button::Right),
        // X11 repeats the current modifier state on press and release.
        Event::Keyboard(keyboard::Event::ModifiersChanged(
            keyboard::Modifiers::empty(),
        )),
        Event::Keyboard(keyboard::Event::ModifiersChanged(
            keyboard::Modifiers::empty(),
        )),
        up(Button::Right),
        up(Button::Right),
    ]);
    let messages: Vec<_> = sim.into_messages().collect();
    assert!(matches!(
        messages.as_slice(),
        [
            Input::Paper(Message::Stroke(_)),
            Input::Paper(Message::Pan(_)),
            Input::Paper(Message::Zoom(..)),
            Input::Press(Trigger::Pen),
            Input::Release(Trigger::Pen),
            Input::Press(Trigger::Pen),
            Input::Interrupt,
            Input::Press(Trigger::Pen),
            Input::Release(Trigger::Pen)
        ]
    ));
}

#[test]
fn closing_an_ordinary_circle_and_pausing_only_writes_ink() {
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("normal.paper");
    let root = temp.path().join("requests");
    fs::create_dir(&root).unwrap();
    let mut app = App::open(&path, Mode::Handoff(root.clone())).unwrap();
    draw_lines(&mut app);
    stroke(&mut app, &ellipse(478., 214., 316., 72.));
    stroke(&mut app, &[Point::new(340., 340.), Point::new(360., 374.)]);
    app.update(Message::Tick(Instant::now() + Duration::from_secs(600)));
    keep(&mut app);
    assert_eq!(fs::read_dir(&root).unwrap().count(), 0);
    assert!(!app.waiting() && !app.previewing());
    drop(app);
    let sheet = Sheet::open(&path).unwrap();
    assert_eq!(sheet.paper().strokes().count(), 4);
    assert!(sheet.paper().animation().is_none());
}

#[test]
fn panning_and_zoom_preserve_world_ink_and_never_write_to_the_log() {
    use digital_paper::paper::Point as World;
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("view.paper");
    let mut app = App::open(&path, Mode::Chat).unwrap();
    let pan = [1400., -1300.];
    app.update(Message::Pan(pan));
    let start = Point::new(120., 110.);
    stroke(&mut app, &[start, Point::new(240., 140.)]);
    let original = frame(&app, temp.path(), "away");
    let log = fs::read(&path).unwrap();
    app.update(Message::ResetView);
    let blank = frame(&app, temp.path(), "home");
    assert!(blank.pixels().iter().all(|p| *p == blank.pixels()[0]));
    assert!(blank.data() != original.data());
    app.update(Message::Pan(pan));
    assert!(original.data() == frame(&app, temp.path(), "back").data());
    app.update(Message::Zoom([start.x, start.y], 2.));
    assert_eq!(log, fs::read(&path).unwrap());
    stroke(&mut app, &[start, Point::new(360., 170.)]);
    drop(app);
    let sheet = Sheet::open(&path).unwrap();
    let ink: Vec<_> = sheet.paper().strokes().map(|(_, p)| p).collect();
    assert_eq!(ink.len(), 2);
    assert_eq!(ink[0], [World(-1280, 1410), World(-1160, 1440)]);
    assert_eq!(ink[0], ink[1]);
}

#[test]
fn a_pinch_moves_the_view_without_inking_sharing_or_accepting() {
    use touch::Event::{FingerLifted, FingerMoved, FingerPressed};
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("pan.paper");
    let root = temp.path().join("requests");
    fs::create_dir(&root).unwrap();
    let mut app = App::open(&path, Mode::Handoff(root.clone())).unwrap();
    draw_lines(&mut app);
    let before = fs::read(&path).unwrap();
    let original = frame(&app, temp.path(), "before");
    let a = touch::Finger(11);
    let b = touch::Finger(17);
    let p = |x| Point::new(x, 250.);
    let mut sim = ui(&app);
    sim.simulate(
        [
            FingerPressed {
                id: a,
                position: p(200.),
            },
            FingerPressed {
                id: b,
                position: p(400.),
            },
            FingerMoved {
                id: a,
                position: p(100.),
            },
            FingerMoved {
                id: b,
                position: p(500.),
            },
            FingerLifted {
                id: b,
                position: p(500.),
            },
            FingerMoved {
                id: a,
                position: p(140.),
            },
            FingerLifted {
                id: a,
                position: p(140.),
            },
        ]
        .map(Event::Touch),
    );
    for m in sim.into_messages().collect::<Vec<_>>() {
        let _ = app.handle(m);
    }
    assert_eq!(fs::read(&path).unwrap(), before);
    assert!(frame(&app, temp.path(), "after").data() != original.data());
    assert_eq!(fs::read_dir(&root).unwrap().count(), 0);
    assert!(!app.waiting() && !app.previewing());
    // A fresh stroke under the new view must reach the correct world coordinates.
    touch_path(&mut app, &[p(300.), p(420.)]);
    drop(app);
    let saved = Sheet::open(&path).unwrap();
    let ink = saved.paper().strokes().last().unwrap().1;
    assert_eq!(
        ink,
        [
            digital_paper::paper::Point(300, 250),
            digital_paper::paper::Point(360, 250)
        ]
    );
}

#[test]
fn a_request_for_clarification_preserves_the_note_until_the_writer_corrects_it() {
    for response in ["unclear", "unsupported"] {
        let temp = tempfile::tempdir().unwrap();
        let path = temp.path().join("draft.paper");
        let root = temp.path().join("requests");
        fs::create_dir(&root).unwrap();
        let mut app = App::open(&path, Mode::Handoff(root.clone())).unwrap();
        draw_lines(&mut app);
        let saved = fs::read(&path).unwrap();
        selection(&mut app);
        let written = frame(&app, temp.path(), "written");
        send(&mut app);
        deterministic_proposal(&directory(&root), 1, response);
        wait_for_reply(&mut app);
        keep(&mut app);
        assert!(written.data() == frame(&app, temp.path(), "clarification").data());
        send(&mut app);
        assert!(!app.waiting() && !app.previewing());
        assert_eq!(fs::read_dir(&root).unwrap().count(), 0);
        key(
            &mut app,
            keyboard::Key::Character("z".into()),
            keyboard::Modifiers::CTRL,
        );
        assert!(written.data() != frame(&app, temp.path(), "correcting").data());
        stroke(&mut app, &[Point::new(460., 410.), Point::new(505., 412.)]);
        assert_eq!(fs::read_dir(&root).unwrap().count(), 0);
        send(&mut app);
        assert!(app.waiting());
        assert_eq!(fs::read(&path).unwrap(), saved);
    }
}

#[test]
fn erasing_cannot_become_a_share_or_ink_when_buttons_overlap() {
    use mouse::{Button, Event as M};
    let dir = tempfile::tempdir().unwrap();
    let app = App::open(&dir.path().join("drag.paper"), Mode::Chat).unwrap();
    let mut sim = ui(&app);
    let at = |y| {
        Event::Mouse(M::CursorMoved {
            position: Point::new(175., y),
        })
    };
    let down = |b| Event::Mouse(M::ButtonPressed(b));
    let up = |b| Event::Mouse(M::ButtonReleased(b));
    let mods = |m| Event::Keyboard(keyboard::Event::ModifiersChanged(m));
    let mut send =
        iced_test::simulator::press_key(keyboard::Key::Named(keyboard::key::Named::Enter), None);
    if let Event::Keyboard(keyboard::Event::KeyPressed { modifiers, .. }) = &mut send {
        *modifiers = keyboard::Modifiers::CTRL;
    }
    sim.simulate([
        at(100.),
        mods(keyboard::Modifiers::SHIFT),
        down(Button::Right),
        up(Button::Right),
        down(Button::Left),
        at(300.),
        mods(keyboard::Modifiers::empty()),
        send,
        down(Button::Right),
        up(Button::Left),
        up(Button::Right),
        down(Button::Right),
        mods(keyboard::Modifiers::SHIFT),
        up(Button::Right),
        down(Button::Left),
        iced_test::simulator::press_key(keyboard::Key::Named(keyboard::key::Named::Escape), None),
        up(Button::Left),
        down(Button::Left),
        Event::Window(iced::window::Event::Unfocused),
        up(Button::Left),
    ]);
    let messages: Vec<_> = sim.into_messages().collect();
    assert!(matches!(
        messages.as_slice(),
        [
            Input::Paper(Message::Erase([175., 100.])),
            Input::Press(Trigger::Pen),
            Input::Interrupt,
            Input::Paper(Message::CancelContact)
        ]
    ));
}

#[test]
fn history_keys_do_not_accept_a_preview_or_erase_under_a_draft() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("preview.paper");
    let root = dir.path().join("requests");
    fs::create_dir(&root).unwrap();
    let mut app = App::open(&path, Mode::Handoff(root.clone())).unwrap();
    draw_lines(&mut app);
    let before = fs::read(&path).unwrap();
    let undo = |app: &mut App| {
        key(
            app,
            keyboard::Key::Character("z".into()),
            keyboard::Modifiers::CTRL,
        )
    };
    let redo = |app: &mut App| {
        key(
            app,
            keyboard::Key::Character("z".into()),
            keyboard::Modifiers::CTRL | keyboard::Modifiers::SHIFT,
        )
    };
    let erase = |app: &mut App| app.update(Message::Erase([214., 215.]));
    selection(&mut app);
    erase(&mut app);
    redo(&mut app);
    send(&mut app);
    erase(&mut app);
    redo(&mut app);
    deterministic_proposal(&directory(&root), 1, "animate_arrow_right");
    deliver(&mut app);
    erase(&mut app);
    redo(&mut app);
    assert!(app.previewing());
    assert_eq!(fs::read(&path).unwrap(), before);
    undo(&mut app);
    assert!(!app.previewing());
    redo(&mut app);
    keep(&mut app);
    assert_eq!(fs::read(&path).unwrap(), before);
    undo(&mut app);
    redo(&mut app);
    drop(app);
    let sheet = Sheet::open(&path).unwrap();
    assert_eq!(sheet.paper().revision(), 4);
    assert_eq!(sheet.paper().strokes().count(), 2);
    assert!(sheet.paper().animation().is_none());
}

#[test]
fn desktop_blank_has_a_small_hint_and_help_does_not_draw() {
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("blank.paper");
    let mut app = App::open(&path, Mode::Chat).unwrap();
    let mut window = Simulator::with_size(Settings::default(), SIZE, app.view());
    assert!(window.find("Shortcuts").is_ok());
    assert!(window.find("Keyboard & pen").is_err());
    assert!(window.find("Untitled").is_err());
    window.simulate([key_event(
        keyboard::Key::Character("H".into()),
        keyboard::Modifiers::SHIFT,
    )]);
    for input in window.into_messages().collect::<Vec<_>>() {
        let _ = app.handle(input);
    }
    let mut help = Simulator::with_size(Settings::default(), SIZE, app.view());
    assert!(help.find("Keyboard & pen").is_ok());
    assert!(help.find("Center all ink").is_ok());
    help.point_at(Point::new(305., 232.));
    help.simulate(iced_test::simulator::click());
    help.tap_key(keyboard::Key::Named(keyboard::key::Named::Escape));
    for input in help.into_messages().collect::<Vec<_>>() {
        let _ = app.handle(input);
    }
    assert!(
        Simulator::with_size(Settings::default(), SIZE, app.view())
            .find("Shortcuts")
            .is_ok()
    );
    assert!(fs::read(path).unwrap().is_empty());
}

#[test]
fn open_paper_keyboard_shortcut_is_discoverable() {
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("blank.paper");
    let mut app = App::open(&path, Mode::Chat).unwrap();
    app.configure(None, temp.path().to_owned(), None).unwrap();
    key(
        &mut app,
        keyboard::Key::Character("o".into()),
        keyboard::Modifiers::CTRL,
    );
    let mut ui = Simulator::with_size(Settings::default(), SIZE, app.view());
    assert!(ui.find("Open a paper").is_ok());
    assert!(ui.find("Save a copy").is_ok());
}

#[test]
fn wacom_barrel_buttons_and_swapped_drivers_never_draw_or_send_on_tap() {
    use mouse::{Button, Event as Mouse};
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("page.paper");
    for (swapped, near, far) in [
        (false, Button::Other(0x14b), Button::Other(0x14c)),
        (false, Button::Middle, Button::Right),
        (true, Button::Right, Button::Middle),
        (true, Button::Other(0x14c), Button::Other(0x14b)),
    ] {
        let mut app = App::open(&path, Mode::Chat).unwrap();
        app.configure(None, temp.path().into(), None).unwrap();
        let pref = temp.path().join("pan-button");
        if swapped && !pref.exists() {
            let _ = app.handle(Input::SwapButtons);
            assert_eq!(fs::read_to_string(pref).unwrap(), "right");
        }
        let mut sim = ui(&app);
        sim.point_at(Point::new(300., 200.));
        sim.simulate([
            Event::Mouse(Mouse::ButtonPressed(near)),
            Event::Mouse(Mouse::CursorMoved {
                position: Point::new(326., 216.),
            }),
            Event::Mouse(Mouse::ButtonReleased(near)),
            Event::Mouse(Mouse::ButtonPressed(far)),
            Event::Mouse(Mouse::ButtonReleased(far)),
            Event::Mouse(Mouse::ButtonPressed(far)),
            Event::Window(iced::window::Event::Unfocused),
            Event::Mouse(Mouse::ButtonReleased(far)),
        ]);
        let inputs = sim.into_messages().collect::<Vec<_>>();
        assert!(matches!(
            inputs.as_slice(),
            [
                Input::Paper(Message::Pan([26., 16.])),
                Input::Press(Trigger::Pen),
                Input::Release(Trigger::Pen),
                Input::Press(Trigger::Pen),
                Input::Interrupt
            ]
        ));
        for input in inputs {
            let _ = app.handle(input);
        }
        assert!(fs::read(&path).unwrap().is_empty());
        assert!(!app.waiting());
    }
}

#[test]
fn wacom_btn_touch_tip_draws_a_stroke_when_forwarded_as_pointer() {
    use mouse::{Button, Event as Mouse};
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("wacom-tip.paper");
    let mut app = App::open(&path, Mode::Chat).unwrap();
    let mut sim = ui(&app);
    sim.point_at(Point::new(120., 140.));
    sim.simulate([
        Event::Mouse(Mouse::CursorMoved {
            position: Point::new(120., 140.),
        }),
        Event::Mouse(Mouse::ButtonPressed(Button::Other(0x14a))), // BTN_TOUCH
        Event::Mouse(Mouse::CursorMoved {
            position: Point::new(180., 160.),
        }),
        Event::Mouse(Mouse::CursorMoved {
            position: Point::new(240., 190.),
        }),
        Event::Mouse(Mouse::ButtonReleased(Button::Other(0x14a))),
    ]);
    let inputs: Vec<_> = sim.into_messages().collect();
    for input in inputs {
        let _ = app.handle(input);
    }
    drop(app);
    let saved = Sheet::open(&path).unwrap();
    assert_eq!(saved.paper().strokes().count(), 1);
}
