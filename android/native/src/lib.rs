//! The activity and all view callbacks run on the same UI thread. Keeping
//! one sheet there avoids exposing Rust pointers or ownership to Java.
use inkmosphere_mobile::{Document, Phase, Point, Pointer, Surface, Tool};
use jni::{
    Env, EnvUnowned,
    errors::ThrowRuntimeExAndDefault,
    objects::{JByteArray, JClass, JFloatArray, JString},
};
use std::{cell::RefCell, io, path::Path};

#[derive(Debug, thiserror::Error)]
enum Error {
    #[error(transparent)]
    Sheet(#[from] io::Error),
    #[error(transparent)]
    Java(#[from] jni::errors::Error),
}

thread_local! {
    static SHEET: RefCell<Option<Surface>> = const { RefCell::new(None) };
}

fn sheet<T>(run: impl FnOnce(&mut Surface) -> io::Result<T>) -> Result<T, Error> {
    SHEET.with_borrow_mut(|slot| {
        let surface = slot
            .as_mut()
            .ok_or_else(|| io::Error::other("Sheet closed"))?;
        Ok(run(surface)?)
    })
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_inkmosphere_Paper_open(
    mut jvm: EnvUnowned,
    _: JClass,
    path: JString,
) {
    jvm.with_env(|_| {
        SHEET.with_borrow_mut(|slot| {
            *slot = Some(Surface::open(Path::new(&path.to_string()))?);
            Ok::<_, Error>(())
        })
    })
    .resolve::<ThrowRuntimeExAndDefault>()
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_inkmosphere_Paper_close(mut jvm: EnvUnowned, _: JClass) {
    jvm.with_env(|_| {
        SHEET.set(None);
        Ok::<_, Error>(())
    })
    .resolve::<ThrowRuntimeExAndDefault>()
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_inkmosphere_Paper_fit(
    mut jvm: EnvUnowned,
    _: JClass,
    width: f32,
    height: f32,
) {
    jvm.with_env(|_| {
        sheet(|s| {
            s.fit([width, height]);
            Ok(())
        })
    })
    .resolve::<ThrowRuntimeExAndDefault>()
}

fn png<'a>(env: &mut Env<'a>, snapshot: Option<Document>) -> Result<JByteArray<'a>, Error> {
    let Some(document) = snapshot else {
        return Ok(JByteArray::null());
    };
    let bytes = document.render()?.encode_png().map_err(io::Error::other)?;
    Ok(env.byte_array_from_slice(&bytes)?)
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_inkmosphere_Paper_share<'a>(
    mut jvm: EnvUnowned<'a>,
    _: JClass,
) -> JByteArray<'a> {
    jvm.with_env(|env| png(env, sheet(|s| s.share())?))
        .resolve::<ThrowRuntimeExAndDefault>()
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_inkmosphere_Paper_touch<'a>(
    mut jvm: EnvUnowned<'a>,
    _: JClass,
    action: i32,
    id: i32,
    time: i64,
    data: JFloatArray,
) -> JByteArray<'a> {
    jvm.with_env(|env| {
        let len = data.len(env)?;
        let mut values = [0.; 32 * 4];
        if len > values.len() || len % 4 != 0 {
            return Err(io::Error::other("Invalid pointer frame").into());
        }
        if len > 0 {
            data.get_region(env, 0, &mut values[..len])?;
        }
        let pointers: Vec<_> = values[..len]
            .as_chunks::<4>()
            .0
            .iter()
            .map(|p| {
                let tool = match p[1] {
                    1. => Tool::Finger,
                    2. => Tool::Stylus,
                    4. => Tool::Eraser,
                    _ => return Err(io::Error::other("Unsupported pointer tool")),
                };
                Ok(Pointer {
                    id: p[0] as u64,
                    tool,
                    at: [p[2], p[3]],
                })
            })
            .collect::<io::Result<_>>()?;
        let phase = match action {
            0 => Phase::Down(id as u64),
            1 => Phase::Up(id as u64),
            2 => Phase::Move,
            _ => Phase::Cancel,
        };
        png(env, sheet(|s| s.input(phase, time as u64, &pointers))?)
    })
    .resolve::<ThrowRuntimeExAndDefault>()
}

#[unsafe(no_mangle)]
pub extern "system" fn Java_dev_inkmosphere_Paper_frame<'a>(
    mut jvm: EnvUnowned<'a>,
    _: JClass,
    saved: bool,
) -> JFloatArray<'a> {
    jvm.with_env(|env| {
        let values = sheet(|s| {
            let mut values = vec![s.camera().scale()];
            let mut append = |line: &[Point]| {
                values.push(line.len() as f32);
                values.extend(line.iter().flat_map(|&point| s.camera().screen(point)));
            };
            if saved {
                for (_, line) in s.paper().strokes() {
                    append(line);
                }
            } else if !s.ink().is_empty() {
                append(s.ink());
            }
            Ok(values)
        })?;
        let out = env.new_float_array(values.len())?;
        out.set_region(env, 0, &values)?;
        Ok::<_, Error>(out)
    })
    .resolve::<ThrowRuntimeExAndDefault>()
}
