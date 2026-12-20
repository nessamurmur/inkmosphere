use inkmosphere_core::paper::{Change, Event, Motion, Paper, Point, Rejection, StrokeId};
use quint_connect::{Config, Driver, Result, State, Step, runner};
use serde::Deserialize;
use std::{
    collections::BTreeSet,
    env,
    io::{self, Write},
    path::Path,
    process::Command,
};

const SHAPES: [&[Point]; 3] = [&[], &[Point(0, 0)], &[Point(0, 0), Point(1, 0)]];

#[derive(Deserialize)]
struct Request {
    id: u32,
    base: u32,
    kind: String,
    arg: u32,
}

impl Request {
    fn event(self) -> Event {
        let edit = self.arg;
        let stroke_id = StrokeId(edit);
        let change = match self.kind.as_str() {
            "Draw" => Change::Draw {
                points: SHAPES[self.arg as usize].to_vec(),
            },
            "Erase" => Change::Erase { stroke_id },
            "Animate" => Change::Animate { stroke_id },
            "AnimateArrowRight" => Change::AnimateArrowRight { stroke_id },
            "Undo" => Change::Undo { animation: edit },
            "UndoInk" => Change::UndoInk { edit },
            "Redo" => Change::Redo { edit },
            kind => panic!("unknown change {kind}"),
        };
        Event {
            id: if self.id == 0 {
                String::new()
            } else {
                self.id.to_string()
            },
            base: self.base,
            change,
        }
    }
}

#[derive(Debug, Deserialize, PartialEq, Eq, PartialOrd, Ord)]
struct Stroke {
    id: u32,
    shape: usize,
}

#[derive(Debug, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
struct View {
    revision: u32,
    strokes: BTreeSet<Stroke>,
    animation: u32,
    target: u32,
    motion: String,
    undo: u32,
    undo_kind: String,
    redo: u32,
    reply: i64,
}

impl View {
    fn read(paper: &Paper, reply: i64) -> Self {
        let strokes = paper
            .strokes()
            .map(|(id, points)| Stroke {
                id: id.0,
                shape: SHAPES
                    .iter()
                    .position(|&p| p == points)
                    .expect("unexpected stroke points"),
            })
            .collect();
        let (animation, target, motion) = match paper.animation() {
            Some(a) => (
                a.revision,
                a.target.0,
                match a.motion {
                    Motion::Reveal => "Animate",
                    Motion::ArrowRight => "AnimateArrowRight",
                },
            ),
            None => (0, 0, ""),
        };
        let (undo, undo_kind) = match paper.undo() {
            Some(Change::Undo { animation }) => (animation, "Undo"),
            Some(Change::UndoInk { edit }) => (edit, "UndoInk"),
            None => (0, ""),
            other => panic!("unexpected undo {other:?}"),
        };
        let redo = match paper.redo() {
            Some(Change::Redo { edit }) => edit,
            None => 0,
            other => panic!("unexpected redo {other:?}"),
        };
        Self {
            revision: paper.revision(),
            strokes,
            animation,
            target,
            motion: motion.into(),
            undo,
            undo_kind: undo_kind.into(),
            redo,
            reply,
        }
    }
}

#[derive(Default)]
struct History {
    paper: Paper,
    events: Vec<Event>,
    reply: i64,
    traces: usize,
    requests: usize,
}

impl State<&mut History> for View {
    fn from_driver(driver: &&mut History) -> Result<Self> {
        let view = View::read(&driver.paper, driver.reply);
        let replay = Paper::replay(driver.events.clone()).expect("accepted log must replay");
        assert_eq!(View::read(&replay, driver.reply), view);
        Ok(view)
    }
}

impl Driver for &mut History {
    type State = View;

    fn config() -> Config {
        Config {
            state: &["view"],
            ..Config::default()
        }
    }

    fn step(&mut self, step: &Step) -> Result {
        if step.action_taken == "init" {
            self.paper = Paper::default();
            self.events.clear();
            self.reply = 0;
            self.traces += 1;
            return Ok(());
        }
        let pick = step.nondet_picks.get("request").expect("missing request");
        let event = Request::deserialize(pick.clone())?.event();
        self.requests += 1;
        self.reply = match self.paper.apply(event.clone()) {
            Ok(revision) => i64::from(revision),
            Err(Rejection::IdConflict) => -1,
            Err(Rejection::Stale) => -2,
            Err(Rejection::Invalid) => -3,
        };
        if self.paper.revision() as usize > self.events.len() {
            self.events.push(event);
        }
        Ok(())
    }
}

#[test]
fn paper_matches_history() -> Result {
    // quint-connect invokes "quint" on PATH. If only npm installed it, give the
    // test its own PATH without modifying the environment of a running process.
    let quint = if cfg!(windows) { "quint.cmd" } else { "quint" };
    let path = env::var_os("PATH").unwrap_or_default();
    if !env::split_paths(&path).any(|dir| dir.join(quint).is_file()) {
        let bin = Path::new("../quint/node_modules/.bin");
        if !bin.join(quint).is_file() {
            assert!(env::var_os("CI").is_none(), "Quint missing in CI");
            writeln!(
                io::stderr(),
                "Skipping history test. Install Quint with npm ci --prefix quint."
            )?;
            return Ok(());
        }
        let paths = std::iter::once(bin.canonicalize()?).chain(env::split_paths(&path));
        let status = Command::new(env::current_exe()?)
            .env("PATH", env::join_paths(paths)?)
            .arg("--nocapture")
            .status()?;
        assert!(status.success());
        return Ok(());
    }

    const TRACES: usize = 100;
    const STEPS: usize = 12;
    let mut driver = History::default();
    let config = runner::RunConfig {
        spec: "../quint/History.qnt".into(),
        main: None,
        init: None,
        step: Some("sample".into()),
        max_samples: Some(TRACES),
        max_steps: Some(STEPS),
        seed: "42".into(),
    };
    runner::run_test(
        &mut driver,
        runner::Config {
            test_name: "History".into(),
            gen_config: config,
        },
    )?;
    assert_eq!(driver.traces, TRACES);
    assert_eq!(driver.requests, TRACES * STEPS);
    writeln!(
        io::stderr(),
        "Replayed {} traces with {} requests",
        driver.traces,
        driver.requests
    )?;
    Ok(())
}
