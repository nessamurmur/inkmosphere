use crate::paper::{Paper, Point, StrokeId, has_width, valid_stroke};
use base64::{Engine, engine::general_purpose::STANDARD};
use serde::{Deserialize, Serialize};
use std::io;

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

/// A line request includes only the circled stroke and its handwritten instruction.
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
    let gap =
        u64::from(first.0.abs_diff(last.0)).pow(2) + u64::from(first.1.abs_diff(last.1)).pow(2);
    twice_area.abs() >= 1_600 && gap <= 24 * 24
}

fn orientation(a: Point, b: Point, p: Point) -> i64 {
    let dx = |q: Point| i64::from(q.0) - i64::from(a.0);
    let dy = |q: Point| i64::from(q.1) - i64::from(a.1);
    dx(b) * dy(p) - dx(p) * dy(b)
}

fn intersects(a: Point, b: Point, c: Point, d: Point) -> bool {
    let overlaps = |a: i32, b: i32, c: i32, d: i32| a.min(b) <= c.max(d) && c.min(d) <= a.max(b);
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
    /// The clipboard and MCP must expose the same ink, even when other strokes
    /// fall between the circle and the handwritten note.
    pub fn render(&self, paper: &Paper) -> io::Result<tiny_skia::Pixmap> {
        self.render_requested(paper, None)
    }

    /// The host adds a dictated request separately, without synthesizing ink.
    pub fn render_requested(
        &self,
        paper: &Paper,
        voice: Option<&str>,
    ) -> io::Result<tiny_skia::Pixmap> {
        if self.revision != paper.revision()
            || (self.note.is_empty() && voice.is_none_or(|s| s.trim().is_empty()))
        {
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
        let mut min = Point(i32::MAX, i32::MAX);
        let mut max = Point(i32::MIN, i32::MIN);
        for (points, _, _) in paths.clone() {
            if !valid_stroke(points) {
                return Err(io::Error::other("Invalid selection coordinates"));
            }
            for &Point(x, y) in points {
                min = Point(min.0.min(x), min.1.min(y));
                max = Point(max.0.max(x), max.1.max(y));
            }
        }
        let size = [max.0.abs_diff(min.0) + 36, max.1.abs_diff(min.1) + 36];
        crate::document::render(size, min, 18, paths)
    }

    pub fn capture(&self, paper: &Paper) -> io::Result<Selection> {
        let pixmap = self.render(paper)?;
        Ok(Selection {
            revision: self.revision,
            stroke_ids: [self.target],
            png: STANDARD.encode(pixmap.encode_png().map_err(io::Error::other)?),
        })
    }
}
