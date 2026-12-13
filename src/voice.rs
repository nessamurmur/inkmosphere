//! Press-to-talk for the Linux canvas. Only an explicit release permits decoding.
use libloading::{Library, Symbol};
use rustix::process::{Pid, Signal, kill_process};
use std::{
    ffi::{CStr, CString, c_char, c_void},
    io::{self, Read},
    os::unix::process::ExitStatusExt,
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::Mutex,
    thread::{self, JoinHandle},
    time::{Duration, Instant},
};

const LIMIT: Duration = Duration::from_secs(30);
const MAX_BYTES: u64 = LIMIT.as_secs() * 16_000 * 2;

type Audio = JoinHandle<io::Result<Vec<u8>>>;

enum Stage {
    Listening(Audio),
    Stopping(Audio),
    Transcribing(JoinHandle<io::Result<String>>),
    Failed(io::Error),
    Done,
}

pub struct Recording {
    source: Child,
    speech: PathBuf,
    stage: Stage,
    deadline: Instant,
}

impl Recording {
    pub fn start() -> io::Result<Self> {
        let speech = std::env::current_exe()?.with_file_name("speech");
        if !speech.join("model").is_dir() || !speech.join("libvosk.so").is_file() {
            return Err(io::Error::other("Install the offline speech files first."));
        }
        let spawn = |program: &str, args: &[&str]| {
            Command::new(program)
                .args(args)
                .stdin(Stdio::null())
                .stdout(Stdio::piped())
                .spawn()
        };
        let source = match spawn(
            "pw-record",
            &["--raw", "--rate=16000", "--channels=1", "--format=s16", "-"],
        ) {
            Ok(child) => child,
            Err(e) if e.kind() == io::ErrorKind::NotFound => spawn(
                "arecord",
                &["-q", "-t", "raw", "-r", "16000", "-f", "S16_LE", "-c", "1"],
            )
            .map_err(|_| io::Error::other("Install pw-record or arecord for voice."))?,
            Err(e) => return Err(e),
        };
        Self::listen(source, speech)
    }

    fn listen(mut source: Child, speech: PathBuf) -> io::Result<Self> {
        let input = source.stdout.take().unwrap();
        let mut recording = Self {
            source,
            speech,
            stage: Stage::Done,
            deadline: Instant::now() + LIMIT,
        };
        recording.stage = Stage::Listening(thread::Builder::new().spawn(move || {
            let mut pcm = Vec::new();
            input.take(MAX_BYTES).read_to_end(&mut pcm)?;
            Ok(pcm)
        })?);
        Ok(recording)
    }

    pub fn finish(&mut self) {
        self.stage = match std::mem::replace(&mut self.stage, Stage::Done) {
            Stage::Listening(audio) => {
                // TERM flushes buffered samples. A recorder that already
                // closed on its own must never submit the partial recording.
                if Instant::now() >= self.deadline
                    || audio.is_finished()
                    || !matches!(self.source.try_wait(), Ok(None))
                    || kill_process(Pid::from_child(&self.source), Signal::TERM).is_err()
                {
                    Stage::Failed(io::Error::other("Recording interrupted. Try again."))
                } else {
                    self.deadline = Instant::now() + Duration::from_secs(2);
                    Stage::Stopping(audio)
                }
            }
            other => other,
        };
    }

    pub fn poll(&mut self) -> Option<io::Result<String>> {
        let result = self.advance().transpose();
        if result.is_some() {
            self.stop();
        }
        result
    }

    fn advance(&mut self) -> io::Result<Option<String>> {
        let stage = std::mem::replace(&mut self.stage, Stage::Done);
        if matches!(stage, Stage::Done) {
            return Ok(None);
        }
        if Instant::now() >= self.deadline {
            return Err(io::Error::new(
                io::ErrorKind::TimedOut,
                "Voice timed out. Try a shorter note.",
            ));
        }
        self.stage = match stage {
            Stage::Listening(audio) => {
                if self.source.try_wait()?.is_some() || audio.is_finished() {
                    return Err(io::Error::other("Recording stopped. Check the microphone."));
                }
                Stage::Listening(audio)
            }
            Stage::Stopping(audio) => match self.source.try_wait()? {
                // Both pw-record and arecord return 1 on deliberate TERM.
                Some(status)
                    if !matches!(status.code(), Some(0 | 1))
                        && status.signal() != Some(Signal::TERM.as_raw()) =>
                {
                    return Err(io::Error::other("Recording interrupted. Try again."));
                }
                Some(_) if audio.is_finished() => {
                    let speech = self.speech.clone();
                    self.deadline = Instant::now() + LIMIT;
                    Stage::Transcribing(thread::Builder::new().spawn(move || {
                        let pcm = audio
                            .join()
                            .map_err(|_| io::Error::other("Recording failed."))??;
                        recognize(&speech, &pcm)
                    })?)
                }
                _ => Stage::Stopping(audio),
            },
            Stage::Transcribing(worker) if worker.is_finished() => {
                return worker
                    .join()
                    .map_err(|_| io::Error::other("Transcription failed."))?
                    .map(Some);
            }
            Stage::Failed(error) => return Err(error),
            other => other,
        };
        Ok(None)
    }

    fn stop(&mut self) {
        let _ = self.source.kill();
        let _ = self.source.wait();
    }
}

impl Drop for Recording {
    fn drop(&mut self) {
        self.stop();
    }
}

fn recognize(speech: &Path, pcm: &[u8]) -> io::Result<String> {
    type Handle = *mut c_void;
    type Free = unsafe extern "C" fn(Handle);
    let (words, tail) = pcm.as_chunks::<2>();
    if pcm.len() as u64 >= MAX_BYTES || !tail.is_empty() {
        return Err(io::Error::other("Incomplete recording. Try again."));
    }
    if pcm.iter().all(|&b| b == 0) {
        return Err(io::Error::other("No speech heard. Try again."));
    }
    let model_path = CString::new(speech.join("model").as_os_str().as_encoded_bytes())?;
    let samples: Vec<_> = words.iter().copied().map(i16::from_le_bytes).collect();

    // Vosk sets process-wide logging hooks when loading a model. A
    // canceled transcription can still be finishing on its own thread.
    static VOSK: Mutex<()> = Mutex::new(());
    let _guard = VOSK
        .lock()
        .map_err(|_| io::Error::other("Restart Inkmosphere to use voice."))?;

    // SAFETY: Signatures match vosk_api.h in the pinned 0.3.45 runtime.
    // Resolve all symbols before allocation. Keep both handles and the
    // result string inside the library lifetime on this one worker.
    unsafe {
        let library = Library::new(speech.join("libvosk.so")).map_err(io::Error::other)?;
        let log_level: Symbol<unsafe extern "C" fn(i32)> = library
            .get(b"vosk_set_log_level")
            .map_err(io::Error::other)?;
        let new_model: Symbol<unsafe extern "C" fn(*const c_char) -> Handle> =
            library.get(b"vosk_model_new").map_err(io::Error::other)?;
        let free_model: Symbol<Free> = library.get(b"vosk_model_free").map_err(io::Error::other)?;
        let new: Symbol<unsafe extern "C" fn(Handle, f32) -> Handle> = library
            .get(b"vosk_recognizer_new")
            .map_err(io::Error::other)?;
        let free: Symbol<Free> = library
            .get(b"vosk_recognizer_free")
            .map_err(io::Error::other)?;
        let accept: Symbol<unsafe extern "C" fn(Handle, *const i16, i32) -> i32> = library
            .get(b"vosk_recognizer_accept_waveform_s")
            .map_err(io::Error::other)?;
        let finish: Symbol<unsafe extern "C" fn(Handle) -> *const c_char> = library
            .get(b"vosk_recognizer_final_result")
            .map_err(io::Error::other)?;
        log_level(-1);
        let model = new_model(model_path.as_ptr());
        if model.is_null() {
            return Err(io::Error::other("Cannot load the offline speech model."));
        }
        let recognizer = new(model, 16_000.);
        free_model(model); // The recognizer holds its own reference.
        if recognizer.is_null() {
            return Err(io::Error::other("Cannot initialize speech recognition."));
        }
        let text = match accept(recognizer, samples.as_ptr(), samples.len() as i32) {
            0 | 1 => match finish(recognizer) {
                result if !result.is_null() => transcript(CStr::from_ptr(result).to_bytes()),
                _ => Err(io::Error::other("No recognition result.")),
            },
            _ => Err(io::Error::other("Cannot recognize this recording.")),
        };
        free(recognizer);
        text
    }
}

fn transcript(result: &[u8]) -> io::Result<String> {
    #[derive(serde::Deserialize)]
    struct ResultText {
        text: String,
    }
    let result: ResultText = serde_json::from_slice(result)?;
    let text = result.text.trim();
    if text.is_empty() {
        return Err(io::Error::other("No speech heard. Try again."));
    }
    Ok(text.to_owned())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn microphone() -> Recording {
        let source = Command::new("cat")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()
            .unwrap();
        Recording::listen(source, PathBuf::new()).unwrap()
    }

    #[test]
    fn interruption_before_release_never_offers_a_transcript() {
        for release in [true, false] {
            let mut mic = microphone();
            mic.source.wait().unwrap();
            if release {
                mic.finish();
            }
            assert!(mic.poll().unwrap().is_err());
            assert!(mic.poll().is_none());
        }
    }

    #[test]
    fn timeout_stops_capture_and_a_late_release_does_nothing() {
        let mut mic = microphone();
        assert!(mic.poll().is_none());
        mic.deadline = Instant::now();
        assert_eq!(
            mic.poll().unwrap().unwrap_err().kind(),
            io::ErrorKind::TimedOut
        );
        assert!(mic.source.try_wait().unwrap().is_some());
        mic.finish();
        assert!(mic.poll().is_none());
    }

    #[test]
    fn dropping_a_hold_stops_the_microphone() {
        let mic = microphone();
        let pid = Pid::from_child(&mic.source);
        drop(mic);
        assert_eq!(
            rustix::process::test_kill_process(pid),
            Err(rustix::io::Errno::SRCH)
        );
    }

    #[test]
    fn only_final_words_can_be_sent() {
        assert!(transcript(br#"{"partial":"please draw"}"#).is_err());
        assert!(transcript(br#"{"text":" "}"#).is_err());
        assert_eq!(
            transcript(br#"{"text":" draw a line "}"#).unwrap(),
            "draw a line"
        );
    }
}
