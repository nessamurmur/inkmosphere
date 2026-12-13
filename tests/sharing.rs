use digital_paper::{
    document::{Document, Region},
    paper::{Change, Event, Paper, Point},
};
use std::process::Command;

fn drawing(lines: &[&[(i32, i32)]]) -> Paper {
    let mut paper = Paper::default();
    for line in lines {
        let points = line.iter().map(|&(x, y)| Point(x, y)).collect();
        paper
            .apply(Event::new(paper.revision(), Change::Draw { points }))
            .unwrap();
    }
    paper
}

#[test]
fn halfway_crop_rounds_once_in_either_pen_direction() {
    let region = Region::new(Point(4, 4), Point(0, 0)).unwrap();
    for reversed in [false, true] {
        let mut line = [(-1, 0), (373, 187)];
        let mut expected = [Point(0, 1), Point(4, 3)];
        if reversed {
            line.reverse();
            expected.reverse();
        }
        let paper = drawing(&[&line]);
        let crop = Document::capture(&paper, Some(region)).unwrap();
        assert_eq!(crop.strokes[0].points, expected);
    }
}

#[test]
fn a_whole_sheet_includes_ink_beyond_a_resized_window() {
    let paper = drawing(&[&[(40, 100), (200, 10)], &[(971, 731)]]);
    let page = Document::capture(&paper, None).unwrap();
    assert_eq!(page.revision, 2);
    assert_eq!(page.strokes.len(), 2);
    assert_eq!(page.size, [967, 757]);
    assert!(Document::capture(&Paper::default(), None).is_err());
}

#[test]
fn a_region_clips_crossing_strokes_without_joining_outside_excursions() {
    let paper = drawing(&[
        &[(10, 10), (110, 10), (110, 45), (10, 45)],
        &[(12, 100), (90, 101)],
        &[(55, 27)],
    ]);
    let region = Region::new(Point(80, 55), Point(20, 5)).unwrap();
    let crop = Document::capture(&paper, Some(region)).unwrap();
    assert_eq!(crop.size, [60, 50]);
    assert_eq!(crop.strokes.len(), 3);
    assert_eq!(crop.strokes[0].points, [Point(0, 5), Point(60, 5)]);
    assert_eq!(crop.strokes[1].points, [Point(60, 40), Point(0, 40)]);
    assert_eq!(crop.strokes[2].points, [Point(35, 22)]);
    assert!(crop.strokes.iter().all(|s| s.id.0 != 2));
    let other = drawing(&[
        &[(0, 10), (920, 10), (920, 45), (0, 45)],
        &[(11, 777), (1234, 2345)],
        &[(55, 27)],
    ]);
    let same = Document::capture(&other, Some(region)).unwrap();
    assert_eq!(
        serde_json::to_vec(&crop).unwrap(),
        serde_json::to_vec(&same).unwrap()
    );
    assert_eq!(crop.render().unwrap().data(), same.render().unwrap().data());
    let empty = Region::new(Point(140, 140), Point(180, 180)).unwrap();
    assert!(Document::capture(&paper, Some(empty)).is_err());
}

#[test]
fn a_client_can_start_before_anything_is_shared() {
    let mut cmd = Command::new(env!("CARGO_BIN_EXE_digital-paper"));
    let output = cmd.arg("mcp").env_remove("DISPLAY").output().unwrap();
    assert!(
        output.status.success(),
        "{:?}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert!(output.stdout.is_empty());
}

use base64::{Engine, engine::general_purpose::STANDARD};
use digital_paper::{
    agent::{Mode, Pending},
    mcp::Action,
    selection::Selection,
    share::Share,
};
use serde_json::{Value, json};
use std::{
    io::{BufRead, BufReader, Write},
    process::{Child, ChildStdout, Stdio},
};
use tiny_skia::Pixmap;

struct Client {
    child: Child,
    replies: BufReader<ChildStdout>,
}

impl Client {
    fn start() -> Self {
        let mut child = Command::new(env!("CARGO_BIN_EXE_digital-paper"))
            .arg("mcp")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .unwrap();
        let replies = BufReader::new(child.stdout.take().unwrap());
        let mut client = Self { child, replies };
        client.request("initialize", json!({"protocolVersion":"2025-11-25"}));
        client
    }
    fn request(&mut self, method: &str, params: Value) -> Value {
        let req = json!({"jsonrpc":"2.0","id":1,"method":method,"params":params});
        writeln!(self.child.stdin.as_mut().unwrap(), "{req}").unwrap();
        let mut line = String::new();
        self.replies.read_line(&mut line).unwrap();
        let response: Value = serde_json::from_str(&line).unwrap();
        response["result"].clone()
    }
    fn call(&mut self, name: &str, args: Value) -> Value {
        self.request("tools/call", json!({"name":name,"arguments":args}))
    }
}
impl Drop for Client {
    fn drop(&mut self) {
        drop(self.child.stdin.take());
        let _ = self.child.wait();
    }
}

#[test]
fn one_running_client_reads_only_explicit_live_snapshots() {
    let mut client = Client::start();
    let tools = client.request("tools/list", json!({}));
    let names: Vec<_> = tools["tools"]
        .as_array()
        .unwrap()
        .iter()
        .map(|t| t["name"].as_str().unwrap())
        .collect();
    assert_eq!(
        names,
        [
            "read_sheet",
            "read_ink",
            "propose_edit",
            "propose_ink",
            "reply_on_paper"
        ]
    );
    for bad in ["../", "/tmp", "", "dc327555-dc24-4ae1-80ef-c71b52471905"] {
        assert_eq!(
            client.call("read_sheet", json!({"share_id":bad}))["isError"],
            true
        );
    }
    let paper = drawing(&[&[(-152, 201), (-25, 209)], &[(1044, 800), (1188, 842)]]);
    let share = Share::drawing(Document::capture(&paper, None).unwrap()).unwrap();
    let id = json!({"share_id":share.id()});
    let mut result = client.call("read_sheet", id.clone());
    let read_id = result["structuredContent"]
        .as_object_mut()
        .unwrap()
        .remove("read_id")
        .unwrap();
    assert!(uuid::Uuid::parse_str(read_id.as_str().unwrap()).is_ok());
    assert_eq!(
        result["structuredContent"],
        json!({"scope":"sheet","revision":2,"size":[1376,677],"paths":2})
    );
    let png = STANDARD
        .decode(result["content"][1]["data"].as_str().unwrap())
        .unwrap();
    assert!(Pixmap::decode_png(&png).is_ok());
    let strokes = client.call("read_ink", id.clone());
    assert_eq!(
        strokes["structuredContent"]["strokes"][0]["points"],
        json!([[18, 18], [145, 26]])
    );
    assert_eq!(client.call("propose_edit",json!({"share_id":share.id(),"action":"animate_left_to_right","revision":2,"stroke_id":1}))["isError"],true);
    assert!(
        client
            .call(
                "read_sheet",
                json!({"share_id":share.id(),"path":"anything"})
            )
            .is_null()
    );
    drop(share);
    assert_eq!(client.call("read_sheet", id)["isError"], true);
    let area = Region::new(Point(-180, 190), Point(0, 220)).unwrap();
    let crop = Share::drawing(Document::capture(&paper, Some(area)).unwrap()).unwrap();
    let vectors = client.call("read_ink", json!({"share_id":crop.id()}));
    assert_eq!(
        vectors["structuredContent"],
        json!({"scope":"region","revision":2,"size":[180,30],"strokes":[{"id":1,"points":[[28,11],[155,19]]}]})
    );
}

#[test]
fn a_line_proposal_must_match_the_read_and_cannot_cross_a_retry() {
    let selection = Selection {
        revision: 7,
        stroke_ids: [digital_paper::paper::StrokeId(6)],
        png: "image".into(),
    };
    let first = Pending::send(&Mode::Chat, selection.clone()).unwrap();
    let first_id = first.share().unwrap().id();
    let prior = Client::start().call("read_sheet", json!({"share_id":first_id}));
    drop(first);
    let mut second = Pending::send(&Mode::Chat, selection).unwrap();
    let id = second.share().unwrap().id();
    assert_ne!(id, first_id);
    let mut args = json!({"share_id":id,"read_id":prior["structuredContent"]["read_id"],"revision":7,"stroke_id":6,"action":"animate_left_to_right"});
    let mut client = Client::start();
    assert_eq!(client.call("propose_edit", args.clone())["isError"], true);
    assert!(second.poll().unwrap().is_none());
    let result = client.call("read_sheet", json!({"share_id":id}));
    assert_eq!(result["structuredContent"]["scope"], "line");
    args["read_id"] = result["structuredContent"]["read_id"].clone();
    assert_eq!(
        client.call("read_ink", json!({"share_id":id}))["isError"],
        true
    );
    let mut wrong = args.clone();
    wrong["stroke_id"] = json!(5);
    assert_eq!(client.call("propose_edit", wrong)["isError"], true);
    assert!(second.poll().unwrap().is_none());
    assert_eq!(Client::start().call("propose_edit", args)["isError"], false);
    assert_eq!(
        second.poll().unwrap().unwrap().action,
        Action::AnimateLeftToRight
    );
}

#[test]
fn signed_world_coordinates_survive_reopening_the_beam_journal() {
    use digital_paper::sheet::Sheet;
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("remote.paper");
    let ink = vec![Point(-33_501, 202_004), Point(84_653, -1_702)];
    let mut sheet = Sheet::open(&path).unwrap();
    sheet
        .commit(Event::new(
            0,
            Change::Draw {
                points: ink.clone(),
            },
        ))
        .unwrap();
    assert!(
        sheet
            .commit(Event::new(
                1,
                Change::Draw {
                    points: vec![Point(4_000_001, 10)]
                }
            ))
            .is_err()
    );
    drop(sheet);
    let sheet = Sheet::open(&path).unwrap();
    assert_eq!(sheet.paper().revision(), 1);
    assert_eq!(sheet.paper().strokes().next().unwrap().1, ink);
}

#[hegel::test]
fn cropped_geometry_never_exposes_world_coordinates(tc: hegel::TestCase) {
    use hegel::generators as gs;
    let x = tc.draw(gs::integers::<i32>().min_value(-500_000).max_value(500_000));
    let y = tc.draw(gs::integers::<i32>().min_value(-500_000).max_value(500_000));
    let ax = tc.draw(gs::integers::<i32>().min_value(-500).max_value(500));
    let ay = tc.draw(gs::integers::<i32>().min_value(-500).max_value(500));
    let paper = drawing(&[&[(x + ax, y + ay), (x + 50, y + 40), (x - ax, y - ay)]]);
    let region = Region::new(Point(x, y), Point(x + 100, y + 80)).unwrap();
    let doc = Document::capture(&paper, Some(region)).unwrap();
    assert!(
        doc.strokes
            .iter()
            .flat_map(|s| &s.points)
            .all(|p| (0..=100).contains(&p.0) && (0..=80).contains(&p.1))
    );
    let centered = drawing(&[&[(ax, ay), (50, 40), (-ax, -ay)]]);
    let crop = Region::new(Point(0, 0), Point(100, 80)).unwrap();
    assert_eq!(
        json!(doc),
        json!(Document::capture(&centered, Some(crop)).unwrap())
    );
}

#[test]
fn only_the_read_target_can_receive_an_arrow_and_the_agent_cannot_keep_it() {
    let selection = Selection {
        revision: 2,
        stroke_ids: [digital_paper::paper::StrokeId(1)],
        png: "image".into(),
    };
    let mut pending = Pending::send(&Mode::Chat, selection).unwrap();
    let id = pending.share().unwrap().id();
    let mut client = Client::start();
    let listed = client.request("tools/list", json!({}));
    let options = &listed["tools"][2]["inputSchema"]["properties"]["action"]["enum"];
    assert!(
        options
            .as_array()
            .unwrap()
            .contains(&json!("animate_arrow_right"))
    );
    let read = client.call("read_sheet", json!({"share_id":id}));
    let args = json!({"share_id":id,"read_id":read["structuredContent"]["read_id"],
        "revision":2,"stroke_id":1,"action":"animate_arrow_right"});
    for (field, value) in [
        ("stroke_id", json!(2)),
        ("revision", json!(3)),
        ("keep", json!(true)),
        ("read_id", json!("wrong")),
        ("code", json!("skip review")),
    ] {
        let mut bad = args.clone();
        bad[field] = value;
        assert_eq!(client.call("propose_edit", bad)["isError"], true);
        assert!(pending.poll().unwrap().is_none());
    }
    let reply = client.call("propose_edit", args.clone());
    assert_eq!(reply["isError"], false);
    assert!(
        reply["content"][0]["text"]
            .as_str()
            .unwrap()
            .contains("arrow")
    );
    let mut alternate = args;
    alternate["action"] = json!("animate_left_to_right");
    assert_eq!(client.call("propose_edit", alternate)["isError"], true);
    assert_eq!(
        pending.poll().unwrap().unwrap().action,
        Action::AnimateArrowRight
    );
}

#[test]
fn a_drawing_can_receive_one_scoped_preview_or_plain_answer() {
    let mut client = Client::start();
    let page = drawing(&[&[(0, 0), (500, 500)]]);
    let crop = Region::new(Point(0, 0), Point(200, 150)).unwrap();
    let publish = || Share::drawing(Document::capture(&page, Some(crop)).unwrap()).unwrap();
    let first = publish();
    let read = client.call("read_sheet", json!({"share_id":first.id()}));
    let key = &read["structuredContent"]["read_id"];
    let mut offer = json!({"share_id":first.id(),"read_id":key,"revision":1,
        "points":[[30,80],[125,80]],"arrow":true});
    for invalid in [
        ("read_id", json!("wrong")),
        ("revision", json!(2)),
        ("points", json!([[30, 80], [232, 80]])),
        ("points", json!([[0, 0], [100, 0]])),
        ("points", json!([[22, 22], [25, 25]])),
        ("points", json!([[0, 0], [110, 80], [120, 80]])),
        ("points", json!([[1, 3], [null, 0]])),
        ("arrow", json!(null)),
        ("extra", json!(true)),
    ] {
        let mut bad = offer.clone();
        bad[invalid.0] = invalid.1;
        assert_eq!(client.call("propose_ink", bad)["isError"], true);
    }
    let second = publish();
    offer["share_id"] = json!(second.id());
    assert_eq!(client.call("propose_ink", offer.clone())["isError"], true);
    offer["share_id"] = json!(first.id());
    for _ in 0..2 {
        assert_eq!(client.call("propose_ink", offer.clone())["isError"], false);
    }
    let mut answer = json!({"share_id":first.id(),"read_id":key,"revision":1,"text":"Which part should I center?"});
    assert_eq!(
        client.call("reply_on_paper", answer.clone())["isError"],
        true
    );
    let read = client.call("read_sheet", json!({"share_id":second.id()}));
    answer["share_id"] = json!(second.id());
    answer["read_id"] = read["structuredContent"]["read_id"].clone();
    for invalid in ["", "two\nlines", "<markup>", &"x".repeat(241)] {
        let mut bad = answer.clone();
        bad["text"] = json!(invalid);
        assert_eq!(client.call("reply_on_paper", bad)["isError"], true);
    }
    assert_eq!(client.call("reply_on_paper", answer)["isError"], false);
    drop(first);
    assert_eq!(client.call("propose_ink", offer)["isError"], true);
    assert_eq!(page.revision(), 1);
}
