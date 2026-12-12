use super::{App, GRAPHITE, Message, NOTE, PAPER, Phase, TEAL};
use crate::paper::Point;
use iced::{
    Color, Event, Point as Position, Rectangle, Renderer, Theme, keyboard, mouse, touch,
    widget::canvas::{self, Action, Frame, Geometry, LineCap, LineJoin, Path, Stroke},
    window,
};

#[derive(Default)]
pub struct Pen {
    path: Vec<Point>,
    finger: Option<touch::Finger>,
}

impl Pen {
    fn push(&mut self, position: Position, bounds: Rectangle) {
        let point = Point(
            (position.x - bounds.x).round() as u32,
            (position.y - bounds.y).round() as u32,
        );
        if self.path.last() != Some(&point) && self.path.len() < 16_384 {
            self.path.push(point);
        }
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
        use mouse::Event as Mouse;
        use touch::Event as Touch;
        let cursor = cursor.position().filter(|&p| bounds.contains(p));
        match *event {
            Event::Mouse(Mouse::ButtonPressed(mouse::Button::Left)) if pen.path.is_empty() => {
                pen.push(cursor?, bounds);
            }
            Event::Mouse(Mouse::CursorMoved { position })
                if pen.finger.is_none() && !pen.path.is_empty() =>
            {
                if bounds.contains(position) {
                    pen.push(position, bounds);
                }
            }
            Event::Mouse(Mouse::ButtonReleased(mouse::Button::Left))
                if pen.finger.is_none() && !pen.path.is_empty() =>
            {
                if let Some(point) = cursor {
                    pen.push(point, bounds);
                }
                return Some(
                    Action::publish(Message::Stroke(std::mem::take(&mut pen.path))).and_capture(),
                );
            }
            Event::Touch(Touch::FingerPressed { id, position })
                if pen.path.is_empty() && bounds.contains(position) =>
            {
                pen.finger = Some(id);
                pen.push(position, bounds);
            }
            Event::Touch(Touch::FingerMoved { id, position }) if pen.finger == Some(id) => {
                if bounds.contains(position) {
                    pen.push(position, bounds);
                }
            }
            Event::Touch(Touch::FingerLifted { id, position }) if pen.finger == Some(id) => {
                if bounds.contains(position) {
                    pen.push(position, bounds);
                }
                pen.finger = None;
                return Some(
                    Action::publish(Message::Stroke(std::mem::take(&mut pen.path))).and_capture(),
                );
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
                let message = match key.as_ref() {
                    keyboard::Key::Named(keyboard::key::Named::Escape) => Message::Cancel,
                    keyboard::Key::Character("z") if modifiers.command() => Message::Undo,
                    _ => return None,
                };
                *pen = Pen::default();
                return Some(Action::publish(message).and_capture());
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
        let animated = self.animated();
        for (id, points) in self.sheet.paper().strokes() {
            if Some(id) == animated {
                let progress = ((self.elapsed() % 2.8) / 1.7).min(1.0);
                let min = points.iter().map(|p| p.0).min().unwrap() as f32;
                let max = points.iter().map(|p| p.0).max().unwrap() as f32;
                let edge = (min - 3.0 + (max - min + 6.0) * progress).max(0.0);
                draw_until(&mut frame, points, GRAPHITE, 3.5, edge);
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
        let writing = matches!(self.phase, Phase::Writing(_));
        draw_line(
            &mut frame,
            &pen.path,
            if writing { NOTE } else { GRAPHITE },
            if writing { 2.6 } else { 3.5 },
        );
        vec![frame.into_geometry()]
    }

    fn mouse_interaction(
        &self,
        _: &Pen,
        bounds: Rectangle,
        cursor: mouse::Cursor,
    ) -> mouse::Interaction {
        if cursor.is_over(bounds) {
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
