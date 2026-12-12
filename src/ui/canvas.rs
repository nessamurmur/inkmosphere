use super::{App, GRAPHITE, Message, NOTE, PAPER, Phase, TEAL};
use crate::paper::{Motion, Point};
use iced::{
    Color, Event, Point as Position, Rectangle, Renderer, Theme, Vector, keyboard, mouse, touch,
    widget::canvas::{self, Action, Frame, Geometry, LineCap, LineJoin, Path, Stroke},
    window,
};
use inkmosphere_core::arrow::{Arrow, PERIOD_SECONDS, TRAVEL_SECONDS, drawn_arrow};
use inkmosphere_core::contact::{Contacts, Tool};

#[derive(Default)]
pub struct Pen {
    drag: Drag,
    contacts: Contacts,
    position: Option<Position>,
    modifiers: keyboard::Modifiers,
    command_pressed_here: bool,
}

#[derive(Default)]
enum Drag {
    #[default]
    Idle,
    Ink(Vec<Point>),
    Erase([f32; 2]),
    Pan(Position),
    Right(Position),
}

impl Pen {
    fn idle(&self) -> bool {
        matches!(self.drag, Drag::Idle) && !self.contacts.active()
    }
}

fn shortcut(key: keyboard::Key<&str>, modifiers: keyboard::Modifiers) -> Option<Message> {
    use keyboard::{Key, key::Named};
    match key {
        Key::Named(Named::Escape) => Some(Message::Cancel),
        Key::Named(Named::Enter) if modifiers == keyboard::Modifiers::COMMAND => {
            Some(Message::Send)
        }
        Key::Named(Named::Home) => Some(Message::ResetView),
        Key::Character(s) if modifiers.command() => match s.to_ascii_lowercase().as_str() {
            "c" if modifiers.shift() => Some(Message::CopyImage),
            "k" if !modifiers.shift() => Some(Message::Keep),
            "z" if modifiers.shift() => Some(Message::Redo),
            "z" => Some(Message::Undo),
            _ => None,
        },
        Key::Character(s) if modifiers.is_empty() => match s {
            "r" => Some(Message::SelectRegion),
            "l" => Some(Message::SelectLine),
            "f" => Some(Message::Fit),
            _ => None,
        },
        _ => None,
    }
}

impl canvas::Program<Message> for App {
    type State = Pen;

    fn update(
        &self,
        pen: &mut Pen,
        event: &Event,
        bounds: Rectangle,
        cursor: mouse::Cursor,
    ) -> Option<Action<Message>> {
        use mouse::{Button, Event as Mouse, ScrollDelta};
        use touch::Event as Touch;
        let publish = |message| Some(Action::publish(message).and_capture());
        let relative = |p: Position| [p.x - bounds.x, p.y - bounds.y];
        let position = pen
            .position
            .or_else(|| cursor.position())
            .filter(|p| bounds.contains(*p));
        match *event {
            Event::Mouse(Mouse::CursorMoved { position: at }) => {
                // A frame can contain several strokes. The frame cursor is already at
                // the last event, so take each pen-down from the ordered motion events.
                pen.position = Some(at);
                match &mut pen.drag {
                    Drag::Pan(last) => {
                        let delta = at - *last;
                        *last = at;
                        return publish(Message::Pan([delta.x, delta.y]));
                    }
                    Drag::Ink(path) => {
                        let point = self.camera.world(relative(at));
                        if path.last() != Some(&point) && path.len() < 16_384 {
                            path.push(point);
                        }
                    }
                    Drag::Right(start) if start.distance(at) > 5. => pen.drag = Drag::Idle,
                    _ => return None,
                }
            }
            Event::Mouse(Mouse::CursorLeft) => {
                pen.position = None;
                if matches!(pen.drag, Drag::Right(_) | Drag::Erase(_)) {
                    pen.drag = Drag::Idle;
                }
                return None;
            }
            Event::Mouse(Mouse::ButtonPressed(button)) => {
                if matches!(pen.drag, Drag::Right(_)) {
                    pen.drag = Drag::Idle;
                    return None;
                }
                if !pen.idle() {
                    return None;
                }
                let at = position?;
                pen.drag = match button {
                    Button::Left if pen.modifiers.shift() => Drag::Erase(relative(at)),
                    Button::Left => Drag::Ink(vec![self.camera.world(relative(at))]),
                    Button::Middle => Drag::Pan(at),
                    Button::Right if pen.modifiers.is_empty() => Drag::Right(at),
                    _ => return None,
                };
            }
            Event::Mouse(Mouse::ButtonReleased(button)) => {
                match (button, std::mem::take(&mut pen.drag)) {
                    (Button::Left, Drag::Ink(path)) => return publish(Message::Stroke(path)),
                    (Button::Left, Drag::Erase(at)) => return publish(Message::Erase(at)),
                    (Button::Middle, Drag::Pan(_)) => {}
                    (Button::Right, Drag::Right(_)) => return publish(Message::Send),
                    (_, other) => {
                        pen.drag = other;
                        return None;
                    }
                }
            }
            Event::Mouse(Mouse::WheelScrolled { delta }) => {
                if matches!(pen.drag, Drag::Right(_)) {
                    pen.drag = Drag::Idle;
                }
                if !pen.idle() {
                    return None;
                }
                let steps = match delta {
                    ScrollDelta::Lines { y, .. } => y,
                    ScrollDelta::Pixels { y, .. } => y / 60.,
                };
                return publish(Message::Zoom(relative(position?), 1.2f32.powf(steps)));
            }
            Event::Touch(Touch::FingerPressed { id, position })
                if matches!(pen.drag, Drag::Idle | Drag::Right(_)) && bounds.contains(position) =>
            {
                pen.drag = Drag::Idle;
                pen.contacts
                    .begin(id.0, Tool::Finger, relative(position), &self.camera);
            }
            Event::Touch(Touch::FingerMoved { id, position }) => {
                if let Some(m) = pen.contacts.moved(id.0, relative(position), &self.camera) {
                    return publish(m);
                }
            }
            Event::Touch(Touch::FingerLifted { id, position }) => {
                if let Some(m) = pen.contacts.end(id.0, relative(position), &self.camera) {
                    return publish(m);
                }
            }
            Event::Touch(Touch::FingerLost { .. }) | Event::Window(window::Event::Unfocused) => {
                *pen = Pen::default()
            }
            Event::Keyboard(keyboard::Event::ModifiersChanged(modifiers)) => {
                pen.modifiers = modifiers;
                if !modifiers.command() {
                    pen.command_pressed_here = false;
                }
                if !modifiers.is_empty() && matches!(pen.drag, Drag::Right(_)) {
                    pen.drag = Drag::Idle;
                }
                return None;
            }
            Event::Keyboard(keyboard::Event::KeyPressed {
                ref key,
                modifiers,
                repeat: false,
                ..
            }) => {
                // A held key can arrive as a first press after a focus transfer.
                // Require the actual shortcut modifier to start on this paper.
                use keyboard::{Key, key::Named};
                let command = if cfg!(target_os = "macos") {
                    Named::Super
                } else {
                    Named::Control
                };
                if key == &Key::Named(command) {
                    pen.command_pressed_here = true;
                    return None;
                }
                if modifiers.command() && !pen.command_pressed_here {
                    return None;
                }
                let message = shortcut(key.as_ref(), modifiers)?;
                if !pen.idle() {
                    if !matches!(message, Message::Cancel) {
                        return None;
                    }
                    pen.drag = Drag::Idle;
                    pen.contacts.cancel();
                    return publish(Message::CancelContact);
                }
                return publish(message);
            }
            _ => return None,
        }
        Some(Action::request_redraw().and_capture())
    }

    fn draw(
        &self,
        pen: &Pen,
        renderer: &Renderer,
        _: &Theme,
        bounds: Rectangle,
        _: mouse::Cursor,
    ) -> Vec<Geometry> {
        let mut frame = Frame::new(renderer, bounds.size());
        frame.fill_rectangle(Position::ORIGIN, bounds.size(), PAPER);
        let [x, y] = self.camera.screen(Point(0, 0));
        frame.translate(Vector::new(x, y));
        frame.scale(self.camera.scale());
        let animated = self.animated();
        for (id, points) in self.sheet.paper().strokes() {
            if animated == Some((id, Motion::ArrowRight)) {
                draw_arrow(&mut frame, points, self.elapsed());
            } else if animated == Some((id, Motion::Reveal)) {
                let progress = ((self.elapsed() % 2.8) / 1.7).min(1.);
                let min = points.iter().map(|p| p.0).min().unwrap() as f32;
                let max = points.iter().map(|p| p.0).max().unwrap() as f32;
                draw_until(
                    &mut frame,
                    points,
                    GRAPHITE,
                    3.5,
                    min - 3. + (max - min + 6.) * progress,
                );
            } else {
                draw_line(&mut frame, points, GRAPHITE, 3.5);
            }
        }
        if let Some(draft) = self.draft() {
            draw_line(&mut frame, &draft.circle, TEAL, 1.7);
            for note in &draft.note {
                draw_line(&mut frame, note, NOTE, 2.6);
            }
        }
        if !matches!(self.phase, Phase::Selecting) {
            let writing = matches!(self.phase, Phase::Writing { .. });
            draw_line(
                &mut frame,
                match &pen.drag {
                    Drag::Ink(path) => path,
                    _ => pen.contacts.ink(),
                },
                if writing { NOTE } else { GRAPHITE },
                if writing { 2.6 } else { 3.5 },
            );
        }
        vec![frame.into_geometry()]
    }

    fn mouse_interaction(
        &self,
        pen: &Pen,
        bounds: Rectangle,
        cursor: mouse::Cursor,
    ) -> mouse::Interaction {
        if matches!(pen.drag, Drag::Pan(_)) {
            mouse::Interaction::Grabbing
        } else if cursor.is_over(bounds) {
            mouse::Interaction::Crosshair
        } else {
            mouse::Interaction::default()
        }
    }
}
fn draw_line(frame: &mut Frame, points: &[Point], color: Color, width: f32) {
    draw_until(frame, points, color, width, f32::INFINITY);
}

fn draw_arrow(frame: &mut Frame, points: &[Point], elapsed: f32) {
    let progress = (elapsed % PERIOD_SECONDS) / TRAVEL_SECONDS;
    let original = drawn_arrow(points);
    let shaft = original.map_or(points, |a| a.shaft);
    let Some(arrow) = Arrow::at(shaft, progress) else {
        draw_line(frame, points, GRAPHITE, 3.5);
        return;
    };
    // Keep the route visible ahead of the tip. The graphite catches up to it
    // and the two rounded wings come to rest on the rightmost point.
    draw_line(frame, shaft, iced::color!(0xb8c9c6), 3.5);
    draw_until(frame, shaft, GRAPHITE, 3.5, arrow.tip[0]);
    if let Some(original) = original {
        frame.with_save(|f| {
            if progress < 1. {
                f.translate(Vector::new(
                    arrow.tip[0] - original.pivot.0 as f32,
                    arrow.tip[1] - original.pivot.1 as f32,
                ));
            }
            draw_line(f, original.head, TEAL, 4.);
        });
        return;
    }
    let head = Path::new(|path| {
        path.move_to(arrow.upper.into());
        path.line_to(arrow.tip.into());
        path.line_to(arrow.lower.into());
    });
    frame.stroke(
        &head,
        Stroke::default()
            .with_color(TEAL)
            .with_width(5.2)
            .with_line_cap(LineCap::Round)
            .with_line_join(LineJoin::Round),
    );
}

// Clip each segment in sheet coordinates, including bends that double back.
fn draw_until(frame: &mut Frame, points: &[Point], color: Color, width: f32, edge: f32) {
    let Some((first, rest)) = points.split_first() else {
        return;
    };
    let pos = |p: &Point| Position::new(p.0 as f32, p.1 as f32);
    if rest.is_empty() {
        frame.fill(&Path::circle(pos(first), width / 2.0), color);
        return;
    }
    let path = Path::new(|p| {
        let mut a = pos(first);
        if a.x <= edge {
            p.move_to(a);
        }
        for q in rest {
            let b = pos(q);
            if (a.x <= edge) != (b.x <= edge) {
                let y = a.y + (b.y - a.y) * (edge - a.x) / (b.x - a.x);
                let cut = Position::new(edge, y);
                if b.x <= edge {
                    p.move_to(cut);
                } else {
                    p.line_to(cut);
                }
            }
            if b.x <= edge {
                p.line_to(b);
            }
            a = b;
        }
    });
    frame.stroke(
        &path,
        Stroke::default()
            .with_color(color)
            .with_width(width)
            .with_line_cap(LineCap::Round)
            .with_line_join(LineJoin::Round),
    );
}
