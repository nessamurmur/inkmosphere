use super::{App, GRAPHITE, Message, NOTE, PAPER, Phase, TEAL};
use crate::paper::{Paper, Point};
use iced::{
    Color, Event, Point as Position, Rectangle, Renderer, Size, Theme, Vector, keyboard, mouse,
    touch,
    widget::canvas::{self, Action, Frame, Geometry, LineCap, LineJoin, Path, Stroke},
    window,
};

pub(super) struct Camera {
    pub offset: Vector,
    scale: f32,
}

impl Default for Camera {
    fn default() -> Self {
        Self {
            offset: Vector::ZERO,
            scale: 1.,
        }
    }
}

impl Camera {
    fn world(&self, position: Position) -> Point {
        let local = position - self.offset;
        Point(
            (local.x / self.scale).round() as i32,
            (local.y / self.scale).round() as i32,
        )
    }

    pub fn zoom(&mut self, at: Position, factor: f32) {
        let next = (self.scale * factor).clamp(0.01, 8.);
        let anchor = at - Position::ORIGIN;
        self.offset = anchor - (anchor - self.offset) * (next / self.scale);
        self.scale = next;
    }

    pub fn fit(&mut self, paper: &Paper, size: Size) {
        let Some((min, max)) = paper.bounds() else {
            return;
        };
        let width = (max.0 - min.0).max(1) as f32;
        let height = (max.1 - min.1).max(1) as f32;
        self.scale = ((size.width - 72.) / width)
            .min((size.height - 72.) / height)
            .clamp(0.00001, 1.);
        let center = Vector::new((min.0 + max.0) as f32, (min.1 + max.1) as f32) * 0.5;
        self.offset = Vector::new(size.width, size.height) * 0.5 - center * self.scale;
    }
}

#[derive(Default)]
pub struct Pen {
    path: Vec<Point>,
    finger: Option<touch::Finger>,
    position: Option<Position>,
    pan: Option<Position>,
    right: Option<Position>,
}

impl Pen {
    fn push(&mut self, point: Point) {
        if self.path.last() != Some(&point) && self.path.len() < 16_384 {
            self.path.push(point);
        }
    }
}

fn shortcut(key: keyboard::Key<&str>, modifiers: keyboard::Modifiers) -> Option<Message> {
    use keyboard::{Key, key::Named};
    match key {
        Key::Named(Named::Escape) => Some(Message::Cancel),
        Key::Named(Named::Enter) if modifiers.command() => Some(Message::Send),
        Key::Named(Named::Home) => Some(Message::ResetView),
        Key::Character(s) if modifiers.command() => match s.to_ascii_lowercase().as_str() {
            "c" if modifiers.shift() => Some(Message::CopyImage),
            "k" => Some(Message::Keep),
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
        let relative = |p: Position| p - Vector::new(bounds.x, bounds.y);
        let position = pen
            .position
            .or_else(|| cursor.position())
            .filter(|p| bounds.contains(*p));
        match *event {
            Event::Mouse(Mouse::CursorMoved { position: at }) => {
                // A frame can contain several strokes. The frame cursor is already at
                // the last event, so take each pen-down from the ordered motion events.
                pen.position = Some(at);
                if pen.right.is_some_and(|p| p.distance(at) > 5.) {
                    pen.right = None;
                }
                if let Some(last) = &mut pen.pan {
                    let delta = at - *last;
                    *last = at;
                    return publish(Message::Pan(delta));
                }
                if pen.path.is_empty() || pen.finger.is_some() {
                    return None;
                }
                pen.push(self.camera.world(relative(at)));
            }
            Event::Mouse(Mouse::CursorLeft) => {
                pen.position = None;
                pen.right = None;
                return None;
            }
            Event::Mouse(Mouse::ButtonPressed(button))
                if pen.path.is_empty() && pen.pan.is_none() =>
            {
                let at = position?;
                pen.right = None;
                match button {
                    Button::Left => pen.push(self.camera.world(relative(at))),
                    Button::Middle => pen.pan = Some(at),
                    Button::Right => pen.right = Some(at),
                    _ => return None,
                }
            }
            Event::Mouse(Mouse::ButtonReleased(Button::Middle)) => {
                pen.pan = None;
            }
            Event::Mouse(Mouse::ButtonReleased(Button::Right)) => {
                if pen.right.take().is_some() && pen.path.is_empty() && pen.pan.is_none() {
                    return publish(Message::Send);
                }
                return None;
            }
            Event::Mouse(Mouse::ButtonReleased(Button::Left))
                if pen.finger.is_none() && !pen.path.is_empty() =>
            {
                return publish(Message::Stroke(std::mem::take(&mut pen.path)));
            }
            Event::Mouse(Mouse::WheelScrolled { delta })
                if pen.path.is_empty() && pen.pan.is_none() =>
            {
                pen.right = None;
                let steps = match delta {
                    ScrollDelta::Lines { y, .. } => y,
                    ScrollDelta::Pixels { y, .. } => y / 60.,
                };
                return publish(Message::Zoom(relative(position?), 1.2f32.powf(steps)));
            }
            Event::Touch(Touch::FingerPressed { id, position })
                if pen.path.is_empty() && pen.pan.is_none() && bounds.contains(position) =>
            {
                pen.right = None;
                pen.finger = Some(id);
                pen.push(self.camera.world(relative(position)));
            }
            Event::Touch(Touch::FingerMoved { id, position }) if pen.finger == Some(id) => {
                pen.push(self.camera.world(relative(position)));
            }
            Event::Touch(Touch::FingerLifted { id, position }) if pen.finger == Some(id) => {
                pen.push(self.camera.world(relative(position)));
                pen.finger = None;
                return publish(Message::Stroke(std::mem::take(&mut pen.path)));
            }
            Event::Touch(Touch::FingerLost { .. }) | Event::Window(window::Event::Unfocused) => {
                *pen = Pen::default()
            }
            Event::Keyboard(keyboard::Event::KeyPressed {
                ref key,
                modifiers,
                repeat: false,
                ..
            }) => {
                let message = shortcut(key.as_ref(), modifiers)?;
                if matches!(message, Message::Cancel) {
                    *pen = Pen::default();
                } else if !pen.path.is_empty() || pen.right.is_some() || pen.pan.is_some() {
                    return None;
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
        frame.translate(self.camera.offset);
        frame.scale(self.camera.scale);
        let animated = self.animated();
        for (id, points) in self.sheet.paper().strokes() {
            if Some(id) == animated {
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
            let writing = matches!(self.phase, Phase::Writing(_));
            draw_line(
                &mut frame,
                &pen.path,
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
        if pen.pan.is_some() {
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
