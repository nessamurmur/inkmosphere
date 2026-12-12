#[path = "support/cli.rs"]
mod cli;
#[path = "support/hand.rs"]
mod hand;

use base64::{Engine, engine::general_purpose::STANDARD};
use digital_paper::{
    agent::Mode,
    paper::StrokeId,
    sheet::Sheet,
    ui::{App, Message, SIZE},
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

fn ui(app: &App) -> Simulator<'_, Message> {
    Simulator::with_size(Settings::default(), SIZE, app.view())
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
        app.update(m);
    }
}

fn click(app: &mut App, label: &str) {
    let mut sim = ui(app);
    sim.click(label).unwrap();
    let messages: Vec<_> = sim.into_messages().collect();
    assert_eq!(messages.len(), 1, "{label}");
    for m in messages {
        app.update(m);
    }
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
    while ui(app).find("Waiting for Codex…").is_ok() {
        assert!(start.elapsed() < Duration::from_secs(185));
        app.update(Message::Tick(Instant::now()));
        std::thread::sleep(Duration::from_millis(50));
    }
}

fn deliver(app: &mut App) {
    wait_for_reply(app);
    if ui(app).find("Keep").is_err() {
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
    click(&mut app, "Send");
    if driver == Driver::CliRetry {
        for (name, hint) in [
            ("02-missing", "Put the Codex CLI on PATH."),
            ("02-failed", "Codex failed. See the terminal."),
            ("02-no-proposal", "No proposal received."),
        ] {
            wait_for_reply(&mut app);
            let failed = frame(&app, &frames, name);
            assert!(ui(&app).find(hint).is_ok(), "{hint}");
            assert!(ui(&app).find("Keep").is_err());
            let retry = ui(&app).find("Retry").unwrap();
            assert_eq!(
                retry.visible_bounds().unwrap().width.round(),
                retry.bounds().width.round()
            );
            assert_eq!(fs::read(&path).unwrap(), before);
            let ink = (failed.width() * 300 * 4) as usize;
            assert!(draft.data()[ink..] == failed.data()[ink..], "Draft changed");
            cli::assert_request_removed();
            if name == "02-missing" {
                cli::install();
            }
            click(&mut app, "Retry");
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
    click(&mut app, "Keep");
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
    click(&mut app, "Undo");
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
    stroke(&mut app, &ellipse(487., 396., 450., 309.));
    assert!(ui(&app).find("Which line? Circle just one.").is_ok());
    click(&mut app, "Dismiss");
    selection(&mut app);
    click(&mut app, "Cancel");
    assert_eq!(fs::read_dir(&root).unwrap().count(), 0);
    assert_eq!(fs::read(&path).unwrap(), original);
    selection(&mut app);
    click(&mut app, "Send");
    deterministic_proposal(&directory(&root), 1, "unclear");
    app.update(Message::Tick(Instant::now()));
    assert!(
        ui(&app)
            .find("What should this line do? Write it again.")
            .is_ok()
    );
    assert!(ui(&app).find("Keep").is_err());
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
        click(&mut app, "Send");
        let request = directory(&root);
        deterministic_proposal(&request, 1, "animate_left_to_right");
        if preview_already_visible {
            deliver(&mut app);
        }
        stroke(&mut app, &[Point::new(30., 500.), Point::new(80., 520.)]);
        assert!(!request.exists());
        app.update(Message::Tick(Instant::now()));
        assert!(ui(&app).find("Keep").is_err());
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
        app.update(m);
    }
}

#[test]
fn touch_can_choose_the_second_line_and_keyboard_undo_survives_the_hint() {
    let temp = tempfile::tempdir().unwrap();
    let path = temp.path().join("page.paper");
    let root = temp.path().join("requests");
    fs::create_dir(&root).unwrap();
    let mut app = App::open(&path, Mode::Handoff(root.clone())).unwrap();
    draw_lines(&mut app);
    touch_path(&mut app, &ellipse(502., 558., 340., 86.));
    assert!(ui(&app).find("Send").is_err());
    for path in hand::request() {
        touch_path(&mut app, &path);
    }
    assert_eq!(fs::read_dir(&root).unwrap().count(), 0);
    click(&mut app, "Send");
    deterministic_proposal(&directory(&root), 2, "animate_left_to_right");
    deliver(&mut app);
    click(&mut app, "Keep");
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
    sim.simulate([undo]);
    let messages: Vec<_> = sim.into_messages().collect();
    assert!(matches!(messages.as_slice(), [Message::Undo]));
    for message in messages {
        app.update(message);
    }
    drop(app);
    let saved = Sheet::open(&path).unwrap();
    assert_eq!(saved.paper().revision(), 4);
    assert_eq!(saved.paper().strokes().count(), 2);
    assert!(saved.paper().animation().is_none());
}
