//! Hosts map device gestures to these intents. Only Stroke contains world coordinates.
//! Viewport positions and deltas use logical display units, independent of pixel density.
use crate::paper::{Change, Paper, Point};
use std::time::Instant;

#[derive(Debug, Clone)]
pub enum Intent {
    Stroke(Vec<Point>),
    Erase([f32; 2]),
    Pan([f32; 2]),
    Zoom([f32; 2], f32),
    Pinch {
        from: [f32; 2],
        to: [f32; 2],
        factor: f32,
    },
    ResetView,
    Fit,
    SelectRegion,
    SelectLine,
    Send,
    CopyImage,
    CancelContact,
    Cancel,
    Keep,
    Undo,
    Redo,
    Tick(Instant),
    Resize([f32; 2]),
}

#[derive(Clone, Copy, Debug)]
pub struct Camera {
    offset: [f64; 2],
    scale: f64,
}

impl Default for Camera {
    fn default() -> Self {
        Self {
            offset: [0.; 2],
            scale: 1.,
        }
    }
}

impl Camera {
    pub fn world(&self, [x, y]: [f32; 2]) -> Point {
        let local = |p: f32, offset: f64| ((f64::from(p) - offset) / self.scale).round() as i32;
        Point(local(x, self.offset[0]), local(y, self.offset[1]))
    }

    pub fn screen(&self, Point(x, y): Point) -> [f32; 2] {
        [
            (f64::from(x) * self.scale + self.offset[0]) as f32,
            (f64::from(y) * self.scale + self.offset[1]) as f32,
        ]
    }

    pub fn scale(&self) -> f32 {
        self.scale as f32
    }

    /// Hit the nearest stroke at contact, with three display units of leeway
    /// beyond the ink. Equal distances select the stroke painted last.
    pub fn erase(&self, paper: &Paper, [x, y]: [f32; 2]) -> Option<Change> {
        let x = (f64::from(x) - self.offset[0]) / self.scale;
        let y = (f64::from(y) - self.offset[1]) / self.scale;
        let mut best = (1.75 + 3. / self.scale).powi(2);
        let mut hit = None;
        for (stroke_id, points) in paper.strokes() {
            let mut start = points[0];
            for &end in points {
                let ax = x - f64::from(start.0);
                let ay = y - f64::from(start.1);
                let dx = f64::from(end.0 - start.0);
                let dy = f64::from(end.1 - start.1);
                // World coordinates are integers. A zero-length segment is a dot.
                let length2 = (dx * dx + dy * dy).max(1.);
                let t = ((ax * dx + ay * dy) / length2).clamp(0., 1.);
                let distance2 = (ax - t * dx).powi(2) + (ay - t * dy).powi(2);
                if distance2 <= best {
                    best = distance2;
                    hit = Some(Change::Erase { stroke_id });
                }
                start = end;
            }
        }
        hit
    }

    pub fn pan(&mut self, delta: [f32; 2]) {
        for (offset, d) in self.offset.iter_mut().zip(delta) {
            *offset += f64::from(d);
        }
    }

    pub fn zoom(&mut self, at: [f32; 2], factor: f32) {
        if !factor.is_finite() || factor <= 0. {
            return;
        }
        let next = (self.scale * f64::from(factor)).clamp(0.00001, 8.);
        for (offset, p) in self.offset.iter_mut().zip(at) {
            let anchor = f64::from(p);
            *offset = anchor - (anchor - *offset) * (next / self.scale);
        }
        self.scale = next;
    }

    pub fn pinch(&mut self, from: [f32; 2], to: [f32; 2], factor: f32) {
        self.zoom(from, factor);
        self.pan([to[0] - from[0], to[1] - from[1]]);
    }

    pub fn fit(&mut self, paper: &Paper, [w, h]: [f32; 2]) {
        let Some((min, max)) = paper.bounds() else {
            return;
        };
        let width = f64::from((max.0 - min.0).max(1));
        let height = f64::from((max.1 - min.1).max(1));
        self.scale = (f64::from(w - 72.) / width)
            .min(f64::from(h - 72.) / height)
            .clamp(0.00001, 1.);
        self.offset = [
            (f64::from(w) - f64::from(min.0 + max.0) * self.scale) / 2.,
            (f64::from(h) - f64::from(min.1 + max.1) * self.scale) / 2.,
        ];
    }
}
