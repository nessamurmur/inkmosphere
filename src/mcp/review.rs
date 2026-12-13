use crate::{document::Document, paper::Point, share::Share};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::{fs, io, path::Path};

#[derive(Serialize, Deserialize, PartialEq, Eq)]
pub(crate) enum Response {
    Ink { revision: u32, points: Vec<Point> },
    Reply(String),
}

impl Share {
    pub(crate) fn response(&self) -> io::Result<Option<Response>> {
        match fs::read(self.path().join("proposal.json")) {
            Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(None),
            result => Ok(Some(serde_json::from_slice(&result?)?)),
        }
    }
}

// A retry of the same tool call is safe. A second response cannot replace
// what the user is reviewing, even if two clients respond simultaneously.
pub(super) fn store(dir: &Path, proposal: &impl Serialize) -> Result<(), &'static str> {
    let path = dir.join("proposal.json");
    let mut temp = tempfile::NamedTempFile::new_in(dir).map_err(|_| "Cannot stage proposal.")?;
    serde_json::to_writer(&mut temp, proposal).map_err(|_| "Cannot write proposal.")?;
    if let Err(e) = temp.persist_noclobber(&path) {
        let prior = fs::read(path).map_err(|_| "Cannot read existing proposal.")?;
        if prior != fs::read(e.file.path()).map_err(|_| "Cannot read proposal.")? {
            return Err("This turn already has a response.");
        }
    }
    Ok(())
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Stroke {
    revision: u32,
    points: Vec<Point>,
    #[serde(default)]
    arrow: bool,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Answer {
    revision: u32,
    text: String,
}

pub(super) fn offer(
    dir: &Path,
    doc: &Document,
    tool: &str,
    args: Value,
) -> Result<&'static str, &'static str> {
    let stale = "Use the revision of the picture you read.";
    if tool == "reply_on_paper" {
        let invalid = "Use a single line of plain text up to 240 characters.";
        let Answer { revision, text } = serde_json::from_value(args).map_err(|_| invalid)?;
        if revision != doc.revision {
            return Err(stale);
        }
        if text.trim() != text
            || !text.chars().any(char::is_alphanumeric)
            || text.contains(['<', '>'])
            || text.contains(char::is_control)
            || text.chars().count() > 240
        {
            return Err(invalid);
        }
        store(dir, &Response::Reply(text))?;
        return Ok("Reply offered on the paper.");
    }
    let invalid = "Use one visible stroke inside the shared picture.";
    let Stroke {
        revision,
        mut points,
        arrow,
    } = serde_json::from_value(args).map_err(|_| invalid)?;
    if revision != doc.revision {
        return Err(stale);
    }
    if !(2..=512).contains(&points.len()) || points.iter().all(|p| *p == points[0]) {
        return Err(invalid);
    }
    let outside =
        |&Point(x, y): &Point| x < 0 || y < 0 || x as u32 > doc.size[0] || y as u32 > doc.size[1];
    if points.iter().any(outside) {
        return Err(invalid);
    }
    if arrow {
        let [tail, tip] = points[..] else {
            return Err("Give just the tail and tip.");
        };
        let dx = f64::from(tip.0 - tail.0);
        let dy = f64::from(tip.1 - tail.1);
        let length = dx.hypot(dy);
        if length < 18. {
            return Err("Give an arrow at least 18 units long.");
        }
        let scale = 0.22_f64.min(18. / length);
        let wing = |side: f64| {
            Point(
                tip.0 - ((dx + side * dy) * scale).round() as i32,
                tip.1 - ((dy - side * dx) * scale).round() as i32,
            )
        };
        points.extend([wing(-0.7), tip, wing(0.7)]);
        if points.iter().any(outside) {
            return Err("Leave room for both wings in the picture.");
        }
    }
    store(dir, &Response::Ink { revision, points })?;
    Ok("Preview proposed. Only the user can keep this stroke.")
}
