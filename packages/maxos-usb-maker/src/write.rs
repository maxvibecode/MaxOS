// SPDX-License-Identifier: GPL-3.0-or-later
//! Copies the MaxOS file to a drive and reads it back.
use crate::drives::{Drive, FileTarget, Target};
use serde::{Deserialize, Serialize};
use std::io::{self, Read, Seek, SeekFrom};
use std::sync::atomic::{AtomicBool, Ordering};

const BLOCK: usize = 4 << 20;

#[derive(Serialize, Deserialize, Debug, Clone)]
#[serde(tag = "stage", rename_all = "lowercase")]
pub enum News {
    Write { done: u64, total: u64 },
    Check { done: u64, total: u64 },
    Done,
    Failed { message: String },
}

/// Memory at an address that is a multiple of 4096, as direct access to drives needs
struct Buffer {
    memory: Vec<u8>,
    start: usize,
}
impl Buffer {
    fn new() -> Self {
        let memory = vec![0u8; BLOCK + 4096];
        let start = memory.as_ptr().align_offset(4096);
        Buffer { memory, start }
    }
    fn get(&mut self) -> &mut [u8] {
        &mut self.memory[self.start..self.start + BLOCK]
    }
}

/// Fills the buffer from the file. The last block is filled up with zeros to a whole 4096.
fn fill(file: &mut std::fs::File, offset: u64, buffer: &mut [u8]) -> io::Result<usize> {
    file.seek(SeekFrom::Start(offset))?;
    let mut got = 0;
    while got < buffer.len() {
        match file.read(&mut buffer[got..])? {
            0 => break,
            n => got += n,
        }
    }
    let whole = got.next_multiple_of(4096);
    buffer[got..whole].fill(0);
    Ok(whole)
}

pub fn write(iso: &str, drive: &Drive, stop: &AtomicBool, news: &mut dyn FnMut(News)) -> Result<(), String> {
    let mut file = std::fs::File::open(iso).map_err(|e| format!("The MaxOS file can't be read: {e}"))?;
    let total = file.metadata().map_err(|e| e.to_string())?.len();
    if total > drive.size {
        return Err("This USB drive is too small.".into());
    }
    let mut target: Box<dyn Target> = if drive.pretend {
        let file = std::fs::OpenOptions::new().read(true).write(true).open(&drive.path).map_err(|e| e.to_string())?;
        Box::new(FileTarget(file))
    } else {
        crate::drives::open(drive).map_err(|e| if e.kind() == io::ErrorKind::ResourceBusy { e.to_string() } else { format!("The USB drive can't be opened: {e}") })?
    };
    let broken = |e: io::Error| format!("The USB drive stopped working while MaxOS was written: {e}. It may be worn out or was pulled out.");
    let (mut buffer, mut back) = (Buffer::new(), Buffer::new());

    // The old table of contents goes first, at both ends, and the new one comes last.
    // An unfinished drive is therefore empty and never half a system.
    let zeros = &buffer.get()[..1 << 20];
    target.write_at(0, zeros).map_err(broken)?;
    target.write_at((drive.size & !4095) - (1 << 20), zeros).map_err(broken)?;
    let mut offsets: Vec<u64> = (0..total).step_by(BLOCK).collect();
    offsets.rotate_left(1);
    let mut done = 0;
    for offset in &offsets {
        if stop.load(Ordering::Relaxed) {
            return Err("stopped".into());
        }
        let size = fill(&mut file, *offset, buffer.get()).map_err(|e| format!("The MaxOS file can't be read: {e}"))?;
        target.write_at(*offset, &buffer.get()[..size]).map_err(broken)?;
        done = (done + size as u64).min(total);
        news(News::Write { done, total });
    }
    target.finish().map_err(broken)?;

    done = 0;
    offsets.rotate_right(1);
    for offset in &offsets {
        if stop.load(Ordering::Relaxed) {
            return Err("stopped".into());
        }
        let size = fill(&mut file, *offset, buffer.get()).map_err(|e| format!("The MaxOS file can't be read: {e}"))?;
        target.read_at(*offset, &mut back.get()[..size]).map_err(broken)?;
        if buffer.get()[..size] != back.get()[..size] {
            return Err("The USB drive doesn't hold what was written to it. It is probably worn out. Please use another one.".into());
        }
        done = (done + size as u64).min(total);
        news(News::Check { done, total });
    }
    Ok(())
}
