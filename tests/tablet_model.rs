use digital_paper::ui::{Input, Message, TabletEvent, ToolKind, tablet::TabletState};
use iced::mouse;
use inkmosphere_core::{
    contact::{Contacts, Tool},
    interaction::{Camera, Intent},
};
use quint_connect::{Config, Driver, Result, State, Step, quint_test, runner};
use serde::Deserialize;
use std::{
    collections::BTreeSet,
    env,
    io::{self, Write},
    path::Path,
    process::Command,
};

const BOUNDS: [f32; 2] = [800., 600.];
const PEN_ID: u64 = 2;

#[derive(Debug, Clone, Copy, Deserialize, PartialEq, Eq)]
#[serde(tag = "tag")]
enum ModelTool {
    Stylus,
    Eraser,
    NoPen,
}

impl ModelTool {
    fn tablet_tool(self) -> ToolKind {
        match self {
            Self::Stylus => ToolKind::Pen,
            Self::Eraser => ToolKind::Eraser,
            Self::NoPen => panic!("tablet event cannot carry NoPen"),
        }
    }

    fn contact_tool(self) -> Tool {
        match self {
            Self::Stylus => Tool::Stylus,
            Self::Eraser => Tool::Eraser,
            Self::NoPen => Tool::Finger,
        }
    }
}

#[derive(Debug, Clone, Copy, Deserialize, PartialEq, Eq)]
#[serde(tag = "tag")]
enum Drag {
    Idle,
    Dot,
    Line,
    Erasing,
}

#[derive(Debug, Deserialize)]
#[serde(tag = "tag", content = "value")]
enum Event {
    Start([(); 0]),
    ProximityIn(ModelTool),
    Hover([(); 0]),
    TipDown(ModelTool),
    TipMove([(); 0]),
    TipUp([(); 0]),
    ProximityOut([(); 0]),
    SurfaceLeave([(); 0]),
    CancelDrag([(); 0]),
    FocusLost([(); 0]),
    Begin(u64),
    Move(u64),
    End(u64),
    BeginPen(ModelTool),
    CancelContacts([(); 0]),
}

#[derive(Debug, Clone, Deserialize, PartialEq, Eq)]
#[serde(tag = "tag", content = "value")]
enum Effect {
    Stroke([(); 0]),
    TouchStroke(Vec<i32>),
    Erase([(); 0]),
    Pinch([(); 0]),
}

#[derive(Debug, Deserialize, PartialEq, Eq)]
struct PenView {
    near: bool,
    positioned: bool,
    tool: ModelTool,
    drag: Drag,
}

#[derive(Debug, Deserialize, PartialEq, Eq)]
struct ContactsView {
    down: BTreeSet<u64>,
    pen: ModelTool,
    path: Vec<i32>,
    navigating: bool,
}

#[derive(Debug, Deserialize, PartialEq, Eq)]
struct StateView {
    tablet: PenView,
    contacts: ContactsView,
    out: Vec<Effect>,
}

#[derive(Debug, Deserialize, PartialEq, Eq)]
struct TabletView {
    state: StateView,
    commits: u32,
}

#[derive(Default)]
struct TabletDriver {
    tablet: TabletState,
    contacts: Contacts,
    camera: Camera,
    out: Vec<Effect>,
    commits: u32,
    seq: u32,
    traces: usize,
    steps: usize,
}

impl TabletDriver {
    fn next_tablet_pos(&mut self) -> [f32; 2] {
        self.seq += 1;
        let x = 10. + ((self.seq * 7) % 700) as f32;
        [x, 100.]
    }

    fn next_contact_pos(&mut self, id: u64) -> [f32; 2] {
        self.seq += 1;
        // Encode the contact ID in y so Camera::default().world records the source of each point.
        [10. + self.seq as f32 * 5., id as f32]
    }

    fn apply_tablet(&mut self, event: TabletEvent) {
        let inputs = self
            .tablet
            .apply(event, &self.camera, mouse::Button::Middle, BOUNDS);
        for input in inputs {
            match input {
                Input::Paper(Message::Stroke(_)) => self.out.push(Effect::Stroke([])),
                Input::Paper(Message::Erase(_)) => self.out.push(Effect::Erase([])),
                other => panic!("unexpected tablet output {other:?}"),
            }
        }
    }

    fn record_contact(&mut self, intent: Option<Intent>) {
        match intent {
            None => {}
            Some(Intent::Stroke(points)) => {
                let ids = points.iter().take(3).map(|p| p.1).collect();
                self.out.push(Effect::TouchStroke(ids));
            }
            Some(Intent::Erase(_)) => self.out.push(Effect::Erase([])),
            Some(Intent::Pinch { .. }) => self.out.push(Effect::Pinch([])),
            Some(other) => panic!("unexpected contact output {other:?}"),
        }
    }

    fn deliver(&mut self, event: Event) {
        self.out.clear();
        let starts = !self.tablet.dragging() && matches!(event, Event::TipDown(_));
        match event {
            Event::Start([]) => {}
            Event::ProximityIn(tool) => self.apply_tablet(TabletEvent::ProximityIn {
                tool: tool.tablet_tool(),
            }),
            Event::Hover([]) => {
                let position = self.next_tablet_pos();
                self.apply_tablet(TabletEvent::Hover { position });
            }
            Event::TipDown(tool) => {
                let position = self.next_tablet_pos();
                self.apply_tablet(TabletEvent::TipDown {
                    tool: tool.tablet_tool(),
                    position,
                });
            }
            Event::TipMove([]) => {
                let position = self.next_tablet_pos();
                self.apply_tablet(TabletEvent::TipMove { position });
            }
            Event::TipUp([]) => {
                let position = self.next_tablet_pos();
                self.apply_tablet(TabletEvent::TipUp { position });
            }
            Event::ProximityOut([]) => {
                self.apply_tablet(TabletEvent::ProximityOut);
            }
            Event::SurfaceLeave([]) => {
                if self.tablet.dragging() {
                    let position = self.next_tablet_pos();
                    self.apply_tablet(TabletEvent::TipUp { position });
                }
                self.apply_tablet(TabletEvent::ProximityOut);
            }
            Event::CancelDrag([]) => {
                self.tablet.cancel_drag();
            }
            Event::FocusLost([]) => {
                self.tablet.cancel();
                self.contacts.cancel();
            }
            Event::Begin(id) => {
                let pos = self.next_contact_pos(id);
                self.contacts.begin(id, Tool::Finger, pos, &self.camera);
            }
            Event::BeginPen(tool) => {
                let pos = self.next_contact_pos(PEN_ID);
                self.contacts
                    .begin(PEN_ID, tool.contact_tool(), pos, &self.camera);
            }
            Event::Move(id) => {
                let pos = self.next_contact_pos(id);
                let intent = self.contacts.moved(id, pos, &self.camera);
                self.record_contact(intent);
            }
            Event::End(id) => {
                let pos = self.next_contact_pos(id);
                let intent = self.contacts.end(id, pos, &self.camera);
                self.record_contact(intent);
            }
            Event::CancelContacts([]) => {
                self.contacts.cancel();
            }
        }
        let strokes = self
            .out
            .iter()
            .filter(|e| matches!(e, Effect::Stroke([])))
            .count() as u32;
        self.commits = if starts { 0 } else { self.commits } + strokes;
    }
}

impl State<&mut TabletDriver> for TabletView {
    fn from_driver(driver: &&mut TabletDriver) -> Result<Self> {
        <Self as State<TabletDriver>>::from_driver(driver)
    }
}

impl State<TabletDriver> for TabletView {
    fn from_driver(driver: &TabletDriver) -> Result<Self> {
        let drag = if !driver.tablet.dragging() {
            Drag::Idle
        } else {
            assert!(!driver.tablet.holding() && !driver.tablet.panning());
            match driver.tablet.ink().len() {
                0 => Drag::Erasing,
                1 => Drag::Dot,
                _ => Drag::Line,
            }
        };
        let tablet = PenView {
            near: driver.tablet.in_proximity(),
            positioned: driver.tablet.has_position(),
            tool: match driver.tablet.tool() {
                ToolKind::Pen => ModelTool::Stylus,
                ToolKind::Eraser => ModelTool::Eraser,
            },
            drag,
        };
        let contacts = ContactsView {
            down: driver.contacts.down_ids().collect(),
            pen: match driver.contacts.pen_tool() {
                Some(Tool::Stylus) => ModelTool::Stylus,
                Some(Tool::Eraser) => ModelTool::Eraser,
                Some(Tool::Finger) | None => ModelTool::NoPen,
            },
            path: driver.contacts.ink().iter().take(3).map(|p| p.1).collect(),
            navigating: driver.contacts.navigating(),
        };
        Ok(TabletView {
            state: StateView {
                tablet,
                contacts,
                out: driver.out.clone(),
            },
            commits: driver.commits,
        })
    }
}

impl Driver for TabletDriver {
    type State = TabletView;

    fn config() -> Config {
        Config {
            state: &[],
            nondet: &["traceStep"],
        }
    }

    fn step(&mut self, step: &Step) -> Result {
        match step.action_taken.as_str() {
            "Init" => {
                self.tablet = TabletState::default();
                self.contacts = Contacts::default();
                self.camera = Camera::default();
                self.out.clear();
                self.commits = 0;
                self.seq = 0;
                self.traces += 1;
            }
            "Deliver" => {
                let pick = step.nondet_picks.get("event").expect("missing event");
                let event = Event::deserialize(pick.clone())?;
                self.steps += 1;
                self.deliver(event);
            }
            other => panic!("unexpected action {other}"),
        }
        Ok(())
    }
}

impl Driver for &mut TabletDriver {
    type State = TabletView;

    fn config() -> Config {
        TabletDriver::config()
    }

    fn step(&mut self, step: &Step) -> Result {
        (*self).step(step)
    }
}

fn ensure_quint(test_name: &str) -> bool {
    let quint = if cfg!(windows) { "quint.cmd" } else { "quint" };
    let path = env::var_os("PATH").unwrap_or_default();
    if env::split_paths(&path).any(|dir| dir.join(quint).is_file()) {
        return true;
    }
    let bin = Path::new("quint/node_modules/.bin");
    if !bin.join(quint).is_file() {
        assert!(env::var_os("CI").is_none(), "Quint missing in CI");
        let _ = writeln!(
            io::stderr(),
            "Skipping {test_name}. Install Quint with npm ci --prefix quint."
        );
        return false;
    }
    let paths =
        std::iter::once(bin.canonicalize().expect("quint bin path")).chain(env::split_paths(&path));
    let status = Command::new(env::current_exe().expect("test binary"))
        .env("PATH", env::join_paths(paths).expect("PATH"))
        .args(["--exact", test_name, "--nocapture"])
        .status()
        .expect("re-exec tablet model test");
    assert!(status.success(), "{test_name} failed");
    false
}

#[test]
fn handlers_match_tablet_model() -> Result {
    if !ensure_quint("handlers_match_tablet_model") {
        return Ok(());
    }
    const TRACES: usize = 200;
    const STEPS: usize = 20;
    let mut driver = TabletDriver::default();
    let config = runner::RunConfig {
        spec: "quint/Tablet.qnt".into(),
        main: None,
        init: None,
        step: None,
        max_samples: Some(TRACES),
        max_steps: Some(STEPS),
        seed: "42".into(),
    };
    runner::run_test(
        &mut driver,
        runner::Config {
            test_name: "Tablet".into(),
            gen_config: config,
        },
    )?;
    assert_eq!(driver.traces, TRACES);
    assert_eq!(driver.steps, TRACES * STEPS);
    writeln!(
        io::stderr(),
        "Replayed {} tablet traces x {} steps ({} events)",
        driver.traces,
        STEPS,
        driver.steps
    )?;
    Ok(())
}

macro_rules! replay_tablet_test {
    ($fn_name:ident, $quint_name:literal) => {
        #[quint_test(spec = "quint/Tablet_test.qnt", test = $quint_name, max_samples = 1, seed = "42")]
        fn $fn_name() -> impl Driver {
            if !ensure_quint(stringify!($fn_name)) {
                return;
            }
            TabletDriver::default()
        }
    };
}

replay_tablet_test!(
    replay_stylus_displaces_fingers,
    "stylusDisplacesFingersTest"
);
replay_tablet_test!(replay_interrupt_finger, "interruptFingerTest");
replay_tablet_test!(replay_interrupt_stylus, "interruptStylusTest");
replay_tablet_test!(replay_first_lifts, "firstLiftsTest");
replay_tablet_test!(replay_second_lifts, "secondLiftsTest");
replay_tablet_test!(replay_finger_stroke, "fingerStrokeTest");
replay_tablet_test!(replay_contact_eraser, "contactEraserTest");
replay_tablet_test!(replay_stroke, "strokeTest");
replay_tablet_test!(replay_raw_leave, "rawLeaveTest");
replay_tablet_test!(replay_surface_leave, "surfaceLeaveTest");
replay_tablet_test!(replay_duplicate_down, "duplicateDownTest");
replay_tablet_test!(replay_cancel, "cancelTest");
