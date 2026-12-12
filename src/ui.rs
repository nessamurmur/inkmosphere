mod canvas;

use crate::{
    agent::{Mode, Pending},
    mcp::{Action, Proposal},
    paper::{Change, Event, Point, StrokeId},
    selection::{Draft, Gesture, interpret},
    sheet::Sheet,
};
use iced::{
    Alignment, Border, Color, Element, Fill, Shadow, Size, Subscription, Theme, Vector, color,
    time::{self, Duration, Instant},
    widget::{Canvas, Row, button, container, opaque, pin, row, stack, text},
    window,
};
use std::{io, path::Path};

pub const SIZE: Size = Size::new(1024.0, 720.0);
const GRAPHITE: Color = color!(0x202d3b);
const TEAL: Color = color!(0x0d756c);
const NOTE: Color = color!(0x215184);
const PAPER: Color = color!(0xfdfcf8);

pub struct App {
    sheet: Sheet,
    mode: Mode,
    phase: Phase,
    notice: Option<String>,
    size: Size,
    started: Instant,
    now: Instant,
}

enum Phase {
    Drawing,
    Writing(Draft),
    Waiting(Draft, Pending),
    Preview(Draft, Proposal),
}

#[derive(Debug, Clone)]
pub enum Message {
    Stroke(Vec<Point>),
    Send,
    Cancel,
    Keep,
    Undo,
    Tick(Instant),
    Resize(Size),
}

impl App {
    pub fn open(path: &Path, mode: Mode) -> io::Result<Self> {
        let sheet = Sheet::open(path)?;
        let now = Instant::now();
        Ok(Self {
            sheet,
            mode,
            phase: Phase::Drawing,
            notice: None,
            size: SIZE,
            started: now,
            now,
        })
    }

    pub fn update(&mut self, message: Message) {
        match message {
            Message::Stroke(points) => self.stroke(points),
            Message::Cancel => {
                self.phase = Phase::Drawing;
                self.notice = None;
            }
            Message::Send => self.send(),
            Message::Keep => {
                if let Phase::Preview(draft, proposal) = &self.phase {
                    if proposal
                        .check(self.sheet.paper().revision(), draft.target)
                        .is_err()
                    {
                        self.phase = Phase::Drawing;
                        self.notice = Some("The page changed. Circle the line again.".into());
                        return;
                    }
                    self.commit(Event::new(
                        proposal.revision,
                        Change::Animate {
                            stroke_id: proposal.stroke_id,
                        },
                    ));
                    self.restart_playback();
                }
            }
            Message::Undo => {
                if let Phase::Writing(draft) = &mut self.phase {
                    if draft.note.pop().is_none() {
                        self.phase = Phase::Drawing;
                    }
                    self.notice = None;
                } else if !matches!(self.phase, Phase::Drawing) {
                    self.update(Message::Cancel);
                } else if let Some(animation) = self.sheet.paper().animation() {
                    self.commit(Event::new(
                        self.sheet.paper().revision(),
                        Change::Undo {
                            animation: animation.revision,
                        },
                    ));
                }
            }
            Message::Tick(now) => {
                self.now = now;
                self.poll();
            }
            Message::Resize(size) => self.size = size,
        }
    }

    fn restart_playback(&mut self) {
        self.started = Instant::now();
        self.now = self.started;
    }

    fn commit(&mut self, event: Event) {
        self.phase = Phase::Drawing;
        self.notice = self
            .sheet
            .commit(event)
            .err()
            .map(|e| format!("Could not save this change. {e}"));
    }

    fn stroke(&mut self, points: Vec<Point>) {
        self.notice = None;
        if let Phase::Writing(draft) = &mut self.phase {
            draft.note.push(points);
            return;
        }
        let paper = self.sheet.paper();
        if matches!(self.phase, Phase::Drawing) {
            match interpret(paper, &points) {
                Gesture::Selected(draft) if paper.animation().is_none() => {
                    self.phase = Phase::Writing(draft);
                    return;
                }
                Gesture::Selected(_) => {
                    self.notice = Some("One animation at a time.".into());
                    self.restart_playback();
                    return;
                }
                Gesture::Unclear(hint) => {
                    self.notice = Some(hint.into());
                    return;
                }
                Gesture::Ink => {}
            }
        }
        self.commit(Event::new(paper.revision(), Change::Draw { points }));
    }

    fn send(&mut self) {
        let Phase::Writing(draft) = &self.phase else {
            return;
        };
        match draft
            .capture(self.sheet.paper())
            .and_then(|s| Pending::send(&self.mode, s))
        {
            Ok(pending) => {
                self.notice = None;
                self.phase = Phase::Waiting(draft.clone(), pending);
            }
            Err(error) => {
                eprintln!("Cannot send selection: {error}");
                self.notice = Some(error.to_string());
            }
        }
    }

    fn poll(&mut self) {
        let Phase::Waiting(draft, pending) = &mut self.phase else {
            return;
        };
        let result = pending.poll();
        let issue = match result {
            Ok(None) => return,
            Ok(Some(proposal)) => match proposal.action {
                Action::AnimateLeftToRight => {
                    self.phase = Phase::Preview(draft.clone(), proposal);
                    self.restart_playback();
                    return;
                }
                Action::Unclear => "What should this line do? Write it again.".into(),
                Action::Unsupported => "Only left-to-right animation is available.".into(),
            },
            Err(ref error) => {
                eprintln!("No agent response: {error}");
                error.to_string()
            }
        };
        if result.is_ok() {
            draft.note.clear();
        }
        self.phase = Phase::Writing(draft.clone());
        self.notice = Some(issue);
    }

    fn draft(&self) -> Option<&Draft> {
        match &self.phase {
            Phase::Writing(d) | Phase::Waiting(d, _) | Phase::Preview(d, _) => Some(d),
            Phase::Drawing => None,
        }
    }

    fn animated(&self) -> Option<StrokeId> {
        if let Phase::Preview(_, p) = &self.phase {
            Some(p.stroke_id)
        } else {
            self.sheet.paper().animation().map(|a| a.target)
        }
    }

    fn elapsed(&self) -> f32 {
        self.now
            .saturating_duration_since(self.started)
            .as_secs_f32()
    }

    pub fn subscription(&self) -> Subscription<Message> {
        let resize = window::resize_events().map(|(_, size)| Message::Resize(size));
        let interval = if self.animated().is_some() {
            16
        } else if matches!(self.phase, Phase::Waiting(..)) {
            100
        } else {
            return resize;
        };
        Subscription::batch([
            resize,
            time::every(Duration::from_millis(interval)).map(Message::Tick),
        ])
    }

    pub fn view(&self) -> Element<'_, Message> {
        let surface = Canvas::new(self).width(Fill).height(Fill);
        let mut page = stack![surface];
        if let Some(controls) = self.controls() {
            let panel = container(controls.align_y(Alignment::Center).spacing(6))
                .padding([6, 8])
                .style(|_| container::Style {
                    background: Some(Color::WHITE.into()),
                    text_color: Some(GRAPHITE),
                    border: Border {
                        radius: 24.0.into(),
                        width: 1.0,
                        color: color!(0xdadfdc),
                    },
                    shadow: Shadow {
                        color: color!(0x173b36, 0.13),
                        offset: Vector::new(0.0, 4.0),
                        blur_radius: 14.0,
                    },
                    ..Default::default()
                });
            if let Some(draft) = self.draft() {
                let right = draft.circle.iter().map(|p| p.0).max().unwrap_or(0) as f32;
                let top = draft.circle.iter().map(|p| p.1).min().unwrap_or(0) as f32;
                let bottom = draft.circle.iter().map(|p| p.1).max().unwrap_or(0) as f32;
                let x = (right - 190.0).clamp(12.0, (self.size.width - 430.0).max(12.0));
                let y = if top >= 74.0 {
                    top - 64.0
                } else {
                    (bottom + 12.0).min(self.size.height - 66.0).max(8.0)
                };
                page = page.push(pin(opaque(panel)).x(x).y(y));
            } else {
                page = page.push(
                    container(opaque(panel))
                        .padding(24)
                        .center_x(Fill)
                        .align_bottom(Fill),
                );
            }
        }
        page.into()
    }

    fn controls(&self) -> Option<Row<'_, Message>> {
        let cancel = || control("Cancel", Message::Cancel, false);
        let hint = |label: &str| {
            container(text(label.to_owned()).size(15).color(GRAPHITE)).padding([4, 10])
        };
        let status = self.notice.as_deref();
        match &self.phase {
            Phase::Writing(draft) => {
                let mut controls = Row::new();
                if let Some(message) = status {
                    controls = controls.push(hint(message));
                } else if draft.note.is_empty() {
                    controls = controls.push(hint("Write a request on the page"));
                }
                controls = controls.push(cancel());
                if !draft.note.is_empty() {
                    let label = if status.is_some() { "Retry" } else { "Send" };
                    controls = controls.push(control(label, Message::Send, true));
                }
                Some(controls)
            }
            Phase::Waiting(..) => Some(row![hint("Waiting for Codex…"), cancel()]),
            Phase::Preview(..) => Some(row![
                hint("Preview · Left to right"),
                cancel(),
                control("Keep", Message::Keep, true)
            ]),
            Phase::Drawing => {
                if let Some(message) = status {
                    let controls = row![hint(message), control("Dismiss", Message::Cancel, false)];
                    Some(if self.animated().is_some() {
                        controls.push(control("Undo", Message::Undo, true))
                    } else {
                        controls
                    })
                } else if self.animated().is_some() && self.elapsed() < 7.0 {
                    Some(row![
                        hint("Animation kept"),
                        control("Undo", Message::Undo, true)
                    ])
                } else {
                    None
                }
            }
        }
    }
}

fn control(
    label: &'static str,
    message: Message,
    primary: bool,
) -> iced::widget::Button<'static, Message> {
    button(text(label).size(15))
        .padding([8, 17])
        .on_press(message)
        .style(move |_: &Theme, status| {
            let hover = matches!(status, button::Status::Hovered | button::Status::Pressed);
            let bg = match (primary, hover) {
                (true, true) => color!(0x095952),
                (true, false) => TEAL,
                (false, true) => color!(0xe6f3ee),
                (false, false) => Color::TRANSPARENT,
            };
            button::Style {
                background: Some(bg.into()),
                text_color: if primary { Color::WHITE } else { TEAL },
                border: Border {
                    radius: 18.0.into(),
                    ..Default::default()
                },
                ..Default::default()
            }
        })
}
