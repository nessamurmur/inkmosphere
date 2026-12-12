//! A frozen, explicitly shared view of the page. Both outputs use the same clipped ink.
use crate::{
    arrow::{Arrow, drawn_arrow},
    paper::{Change, Motion, Paper, Point, StrokeId, valid_stroke},
};
use serde::{Deserialize, Serialize};
use std::io;
use tiny_skia::{Color, LineCap, LineJoin, Paint, PathBuilder, Pixmap, Stroke, Transform};

#[derive(Clone, Copy, Debug)]
pub struct Region {
    pub min: Point,
    pub max: Point,
}

// Segment parameter with positive denominator. Keep a boundary intersection
// exact until rounding to local ink units. i128 covers products of any two
// differences of i32 coordinates, even before clipping.
#[derive(Clone, Copy)]
struct Fraction(i128, i128);

impl Fraction {
    fn before(self, other: Self) -> bool {
        self.0 * other.1 < other.0 * self.1
    }

    fn local(self, a: i32, b: i32, origin: i32) -> i32 {
        let Self(n, d) = self;
        let scaled = (i128::from(a) - i128::from(origin)) * d + n * (i128::from(b) - i128::from(a));
        // After clipping, scaled is nonnegative. Round half units up.
        ((scaled + d / 2) / d) as i32
    }
}

impl Region {
    pub fn new(a: Point, b: Point) -> Option<Self> {
        if !valid_stroke(&[a, b]) {
            return None;
        }
        let min = Point(a.0.min(b.0), a.1.min(b.1));
        let max = Point(a.0.max(b.0), a.1.max(b.1));
        (max.0 - min.0 >= 4 && max.1 - min.1 >= 4).then_some(Self { min, max })
    }

    fn contains(self, Point(x, y): Point) -> bool {
        (self.min.0..=self.max.0).contains(&x) && (self.min.1..=self.max.1).contains(&y)
    }

    /// A stroke can cross the view even when both endpoints lie outside it.
    pub fn intersects(self, points: &[Point]) -> bool {
        points.first().is_some_and(|&p| self.contains(p))
            || points
                .windows(2)
                .any(|pair| self.clip(pair[0], pair[1]).is_some())
    }

    // Intersect the segment's parameter range with each axis, then rebase to the crop.
    fn clip(self, a: Point, b: Point) -> Option<(Point, Point)> {
        let (mut start, mut end) = (Fraction(0, 1), Fraction(1, 1));
        for (p, q, lo, hi) in [
            (a.0, b.0, self.min.0, self.max.0),
            (a.1, b.1, self.min.1, self.max.1),
        ] {
            if p == q {
                if p < lo || p > hi {
                    return None;
                }
            } else {
                let [p, q, lo, hi] = [p, q, lo, hi].map(i128::from);
                let (entry, exit) = if p < q {
                    (Fraction(lo - p, q - p), Fraction(hi - p, q - p))
                } else {
                    (Fraction(p - hi, p - q), Fraction(p - lo, p - q))
                };
                if start.before(entry) {
                    start = entry;
                }
                if exit.before(end) {
                    end = exit;
                }
                if end.before(start) {
                    return None;
                }
            }
        }
        let at = |t: Fraction| Point(t.local(a.0, b.0, self.min.0), t.local(a.1, b.1, self.min.1));
        Some((at(start), at(end)))
    }

    fn collect(self, id: StrokeId, points: &[Point], out: &mut Vec<Ink>) {
        let mut path = vec![];
        for (&a, &b) in points
            .iter()
            .zip(points.iter().skip(1).chain(points.last()))
        {
            if let Some((p, q)) = self.clip(a, b) {
                if path.is_empty() {
                    path.push(p);
                }
                if path.last() != Some(&q) {
                    path.push(q);
                }
            }
            if !self.contains(b) && !path.is_empty() {
                out.push(Ink {
                    id,
                    points: std::mem::take(&mut path),
                });
            }
        }
        if !path.is_empty() {
            out.push(Ink { id, points: path });
        }
    }
}

#[derive(Serialize, Deserialize)]
pub struct Ink {
    pub id: StrokeId,
    pub points: Vec<Point>,
}

#[derive(Clone, Copy, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Scope {
    Sheet,
    Region,
}

#[derive(Serialize, Deserialize)]
pub struct Document {
    pub scope: Scope,
    pub revision: u32,
    pub size: [u32; 2],
    pub strokes: Vec<Ink>,
}

impl Document {
    pub fn capture(paper: &Paper, region: Option<Region>) -> io::Result<Self> {
        Self::capture_with_origin(paper, region).map(|(doc, _)| doc)
    }

    /// Return an ordinary drawing change for review. The origin stays on the
    /// user's device. A provider never chooses a world position or an event ID.
    pub fn preview_ink(
        paper: &Paper,
        region: Option<Region>,
        revision: u32,
        mut points: Vec<Point>,
    ) -> io::Result<Change> {
        if paper.revision() != revision
            || !(2..=512).contains(&points.len())
            || points.iter().all(|p| *p == points[0])
        {
            return Err(io::Error::other("Stale or empty drawing proposal"));
        }
        let (doc, origin) = Self::capture_with_origin(paper, region)?;
        for point in &mut points {
            if point.0 < 0
                || point.1 < 0
                || point.0 as u32 > doc.size[0]
                || point.1 as u32 > doc.size[1]
            {
                return Err(io::Error::other("Proposed ink leaves this picture"));
            }
            point.0 = origin
                .0
                .checked_add(point.0)
                .ok_or_else(|| io::Error::other("Invalid x"))?;
            point.1 = origin
                .1
                .checked_add(point.1)
                .ok_or_else(|| io::Error::other("Invalid y"))?;
        }
        if !valid_stroke(&points) {
            return Err(io::Error::other("Proposed ink leaves the paper"));
        }
        Ok(Change::Draw { points })
    }

    fn capture_with_origin(paper: &Paper, region: Option<Region>) -> io::Result<(Self, Point)> {
        let mut strokes = Vec::new();
        // A kept arrow shares its stationary head under the original stroke ID.
        // Clip it with the same rules as ink. Preview never enters the Paper.
        let head = paper.animation().and_then(|a| {
            if a.motion != Motion::ArrowRight {
                return None;
            }
            let ink = paper.stroke(a.target)?;
            if drawn_arrow(ink).is_some() {
                return None;
            }
            Some((a.target, Arrow::at(ink, 1.)?.points()))
        });
        let paths = paper
            .strokes()
            .chain(head.as_ref().map(|(id, points)| (*id, points.as_slice())));
        let (scope, size, origin) = if let Some(r) = region {
            for (id, points) in paths {
                r.collect(id, points, &mut strokes);
            }
            (
                Scope::Region,
                [r.max.0.abs_diff(r.min.0), r.max.1.abs_diff(r.min.1)],
                r.min,
            )
        } else {
            // The view can be anywhere on the sheet. Bound all of the actual ink.
            let (mut min, mut max) = paper
                .bounds()
                .ok_or_else(|| io::Error::other("Draw something first."))?;
            if let Some((_, wings)) = head {
                for Point(x, y) in wings {
                    min = Point(min.0.min(x), min.1.min(y));
                    max = Point(max.0.max(x), max.1.max(y));
                }
            }
            for (id, points) in paths {
                strokes.push(Ink {
                    id,
                    points: points
                        .iter()
                        .map(|&Point(x, y)| Point(x - min.0 + 18, y - min.1 + 18))
                        .collect(),
                });
            }
            (
                Scope::Sheet,
                [max.0.abs_diff(min.0) + 36, max.1.abs_diff(min.1) + 36],
                Point(min.0 - 18, min.1 - 18),
            )
        };
        if strokes.is_empty() {
            return Err(io::Error::other("No ink in this area."));
        }
        Ok((
            Self {
                scope,
                revision: paper.revision(),
                size,
                strokes,
            },
            origin,
        ))
    }

    pub fn render(&self) -> io::Result<Pixmap> {
        render(
            self.size,
            Point(0, 0),
            0,
            self.strokes
                .iter()
                .map(|s| (s.points.as_slice(), [31, 42, 58], 3.5)),
        )
    }
}

pub(crate) fn render<'a>(
    [width, height]: [u32; 2],
    origin: Point,
    pad: i32,
    paths: impl Iterator<Item = (&'a [Point], [u8; 3], f32)>,
) -> io::Result<Pixmap> {
    let scale = 2.0_f32.min(1600.0 / width.max(height) as f32);
    let mut pixmap = Pixmap::new(
        (width as f32 * scale).ceil() as u32,
        (height as f32 * scale).ceil() as u32,
    )
    .ok_or_else(|| io::Error::other("Cannot render ink."))?;
    pixmap.fill(Color::WHITE);
    let map = |Point(x, y): Point| {
        (
            ((x - origin.0 + pad) as f32) * scale,
            ((y - origin.1 + pad) as f32) * scale,
        )
    };
    for (points, [r, g, b], weight) in paths {
        let Some((&first, rest)) = points.split_first() else {
            continue;
        };
        let mut paint = Paint::default();
        paint.set_color_rgba8(r, g, b, 255);
        let (x, y) = map(first);
        let mut path = PathBuilder::new();
        path.move_to(x, y);
        for &point in rest {
            let (x, y) = map(point);
            path.line_to(x, y);
        }
        if rest.is_empty() {
            path.line_to(x + 0.1, y);
        }
        let style = Stroke {
            width: (weight * scale).max(1.),
            line_cap: LineCap::Round,
            line_join: LineJoin::Round,
            ..Default::default()
        };
        if let Some(path) = path.finish() {
            pixmap.stroke_path(&path, &paint, &style, Transform::identity(), None);
        }
    }
    Ok(pixmap)
}
