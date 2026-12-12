//! The moving arrowhead lives in paper coordinates. Its resting pose also
//! gives clients a static representation of the accepted motion.
use crate::paper::Point;

pub const TRAVEL_SECONDS: f32 = 1.8;
pub const PERIOD_SECONDS: f32 = 2.65;

/// A single pen stroke can already have a hand-drawn head. Retain its points
/// for the moving tip instead of inserting a second one at the same location.
#[derive(Clone, Copy)]
pub struct DrawnArrow<'a> {
    pub shaft: &'a [Point],
    pub head: &'a [Point],
    pub pivot: Point,
}

pub fn drawn_arrow(ink: &[Point]) -> Option<DrawnArrow<'_>> {
    if ink.len() < 5 {
        return None;
    }
    let right = ink.iter().map(|p| p.0).max()?;
    let span = right - ink.iter().map(|p| p.0).min()?;
    let tolerance = (span / 100).clamp(1, 5);
    let backwards = ink[0].0 > ink.last()?.0;
    let index = |i| if backwards { ink.len() - 1 - i } else { i };
    let at = |i| ink[index(i)];
    // A pen travels along the shaft, draws one wing, returns to the tip and
    // draws the opposite wing. Allow a small miss when retracing the tip.
    let start =
        (1..ink.len() - 3).find(|&i| right - at(i).0 <= tolerance && at(i + 1).0 < at(i).0)?;
    let pivot = at(start);
    let end = at(ink.len() - 1);
    if pivot.0 - end.0 <= tolerance || (end.1 - pivot.1).abs() <= tolerance {
        return None;
    }
    let side = (end.1 - pivot.1).signum();
    let mut first_wing = false;
    let mut returned = false;
    for i in start + 1..ink.len() {
        let back = pivot.0 - at(i).0;
        let offset = (at(i).1 - pivot.1) * side;
        if back > span / 3 || offset.abs() > span / 3 {
            return None;
        }
        first_wing |= back > tolerance && offset < -tolerance;
        returned |= first_wing && back.abs() <= tolerance && offset.abs() <= tolerance;
    }
    if !returned {
        return None;
    }
    let k = index(start);
    let (shaft, head) = if backwards {
        (&ink[k..], &ink[..=k])
    } else {
        (&ink[..=k], &ink[k..])
    };
    Some(DrawnArrow { shaft, head, pivot })
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Arrow {
    pub tip: [f32; 2],
    pub upper: [f32; 2],
    pub lower: [f32; 2],
}

impl Arrow {
    pub fn at(points: &[Point], progress: f32) -> Option<Self> {
        let left = points.iter().map(|p| p.0).min()? as f64;
        let right = points.iter().map(|p| p.0).max()? as f64;
        if left == right || !progress.is_finite() {
            return None;
        }
        let length = ((right - left) * 0.25).min(21.0);
        // Leave room for both wings at the start. Ease into the final pause.
        let t = f64::from(progress.clamp(0., 1.));
        let travel = t + 0.55 * t * (1. - t) * (2. * t - 1.);
        let x = right - (right - left - length * 1.25) * (1. - travel);
        let y = height(points, x)?;
        // A short chord smooths pen jitter. Even on a steep bend the head
        // remains recognizably right-facing.
        let slope = ((y - height(points, x - length)?) / length).clamp(-0.45, 0.45);
        let dx = length / slope.hypot(1.);
        let dy = dx * slope;
        let wing = |side: f64| [(x - dx - side * dy) as f32, (y - dy + side * dx) as f32];
        Some(Self {
            tip: [x as f32, y as f32],
            upper: wing(-0.55),
            lower: wing(0.55),
        })
    }

    pub fn points(self) -> [Point; 3] {
        [self.upper, self.tip, self.lower].map(|[x, y]| Point(x.round() as i32, y.round() as i32))
    }
}

// Use the first crossing from the leftmost end for a stroke that doubles back.
fn height(points: &[Point], x: f64) -> Option<f64> {
    let crossing = |pair: &[Point]| {
        let [a, b] = if pair[0].0 <= pair[1].0 {
            [pair[0], pair[1]]
        } else {
            [pair[1], pair[0]]
        };
        if a.0 == b.0 || x < f64::from(a.0) || x > f64::from(b.0) {
            return None;
        }
        let fraction = (x - f64::from(a.0)) / (f64::from(b.0) - f64::from(a.0));
        Some(f64::from(a.1) + fraction * (f64::from(b.1) - f64::from(a.1)))
    };
    let first = points.first()?;
    let last = points.last()?;
    if (first.0, first.1) > (last.0, last.1) {
        points.windows(2).rev().find_map(crossing)
    } else {
        points.windows(2).find_map(crossing)
    }
}
