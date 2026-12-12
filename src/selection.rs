use crate::paper::{Paper, Point, StrokeId, has_width, valid_stroke};
use base64::{Engine, engine::general_purpose::STANDARD};
use serde::{Deserialize, Serialize};
use std::io;
use tiny_skia::{Color, LineCap, LineJoin, Paint, PathBuilder, Pixmap, Stroke, Transform};

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Gesture {
    Ink,
    Unclear(&'static str),
    Selected(Draft),
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Draft {
    pub revision: u32,
    pub target: StrokeId,
    pub circle: Vec<Point>,
    pub note: Vec<Vec<Point>>,
}

/// The only document data the MCP process receives.
#[derive(Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Selection {
    pub revision: u32,
    pub stroke_ids: [StrokeId; 1],
    pub png: String,
}

pub fn interpret(paper: &Paper, points: &[Point]) -> Gesture {
    if paper.revision() == 0 || !is_loop(points) {
        return Gesture::Ink;
    }
    let mut target = None;
    for (id, stroke) in paper.strokes() {
        let crossed = stroke
            .windows(2)
            .any(|pair| edges(points).any(|(a, b)| intersects(pair[0], pair[1], a, b)));
        if crossed {
            return Gesture::Unclear("The circle crosses ink. Circle one whole line.");
        }
        if contains(points, stroke[0]) {
            if target.is_some() {
                return Gesture::Unclear("Which line? Circle just one.");
            }
            if !has_width(stroke) {
                return Gesture::Unclear("Circle a line that spans left to right.");
            }
            target = Some(id);
        }
    }
    match target {
        Some(target) => Gesture::Selected(Draft {
            revision: paper.revision(),
            target,
            circle: points.to_vec(),
            note: vec![],
        }),
        None => Gesture::Ink,
    }
}

fn edges(points: &[Point]) -> impl Iterator<Item = (Point, Point)> + '_ {
    points
        .iter()
        .copied()
        .zip(points.iter().copied().cycle().skip(1))
}

fn is_loop(points: &[Point]) -> bool {
    if points.len() < 5 || !valid_stroke(points) {
        return false;
    }
    let first = points[0];
    let last = points[points.len() - 1];
    let twice_area: i64 = edges(points)
        .map(|(a, b)| i64::from(a.0) * i64::from(b.1) - i64::from(b.0) * i64::from(a.1))
        .sum();
    let gap = first.0.abs_diff(last.0).pow(2) + first.1.abs_diff(last.1).pow(2);
    twice_area.abs() >= 1_600 && gap <= 24 * 24
}

fn orientation(a: Point, b: Point, p: Point) -> i64 {
    let dx = |q: Point| i64::from(q.0) - i64::from(a.0);
    let dy = |q: Point| i64::from(q.1) - i64::from(a.1);
    dx(b) * dy(p) - dx(p) * dy(b)
}

fn intersects(a: Point, b: Point, c: Point, d: Point) -> bool {
    let overlaps = |a: u32, b: u32, c: u32, d: u32| a.min(b) <= c.max(d) && c.min(d) <= a.max(b);
    overlaps(a.0, b.0, c.0, d.0)
        && overlaps(a.1, b.1, c.1, d.1)
        && orientation(a, b, c).signum() * orientation(a, b, d).signum() <= 0
        && orientation(c, d, a).signum() * orientation(c, d, b).signum() <= 0
}

fn contains(polygon: &[Point], point: Point) -> bool {
    edges(polygon)
        .filter(|&(a, b)| {
            (a.1 > point.1) != (b.1 > point.1) && (orientation(a, b, point) > 0) == (b.1 > a.1)
        })
        .count()
        % 2
        == 1
}

impl Draft {
    pub fn capture(&self, paper: &Paper) -> io::Result<Selection> {
        if self.revision != paper.revision() || self.note.is_empty() {
            return Err(io::Error::other("Circle a line and write a fresh request."));
        }
        let target = paper
            .stroke(self.target)
            .ok_or_else(|| io::Error::other("Line missing"))?;
        let paths = std::iter::once((target, [31, 42, 58], 3.5))
            .chain(std::iter::once((
                self.circle.as_slice(),
                [58, 137, 143],
                1.7,
            )))
            .chain(self.note.iter().map(|s| (s.as_slice(), [28, 71, 119], 2.6)));
        let mut min = Point(u32::MAX, u32::MAX);
        let mut max = Point(0, 0);
        for (points, _, _) in paths.clone() {
            if !valid_stroke(points) {
                return Err(io::Error::other("Invalid selection coordinates"));
            }
            for &Point(x, y) in points {
                min = Point(min.0.min(x), min.1.min(y));
                max = Point(max.0.max(x), max.1.max(y));
            }
        }
        let width = (max.0 - min.0 + 36) as f32;
        let height = (max.1 - min.1 + 36) as f32;
        let scale = 2.0_f32.min(1600.0 / width.max(height));
        let mut pixmap = Pixmap::new(
            (width * scale).ceil() as u32,
            (height * scale).ceil() as u32,
        )
        .ok_or_else(|| io::Error::other("Cannot render selection"))?;
        pixmap.fill(Color::WHITE);
        let map = |Point(x, y): Point| {
            (
                ((x - min.0 + 18) as f32) * scale,
                ((y - min.1 + 18) as f32) * scale,
            )
        };
        for (points, [r, g, b], weight) in paths {
            let mut paint = Paint::default();
            paint.set_color_rgba8(r, g, b, 255);
            let (x, y) = map(points[0]);
            let mut path = PathBuilder::new();
            path.move_to(x, y);
            for point in &points[1..] {
                let (x, y) = map(*point);
                path.line_to(x, y);
            }
            if points.len() == 1 {
                path.line_to(x + 0.1, y);
            }
            let style = Stroke {
                width: weight * scale,
                line_cap: LineCap::Round,
                line_join: LineJoin::Round,
                ..Stroke::default()
            };
            if let Some(path) = path.finish() {
                pixmap.stroke_path(&path, &paint, &style, Transform::identity(), None);
            }
        }
        Ok(Selection {
            revision: self.revision,
            stroke_ids: [self.target],
            png: STANDARD.encode(pixmap.encode_png().map_err(io::Error::other)?),
        })
    }
}
