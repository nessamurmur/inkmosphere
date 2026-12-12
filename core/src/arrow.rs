//! The moving arrowhead lives in paper coordinates. Its resting pose also
//! gives clients a static representation of the accepted motion.
use crate::paper::Point;

pub const TRAVEL_SECONDS: f32 = 1.8;
pub const PERIOD_SECONDS: f32 = 2.65;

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
