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
    copy(&mut file, total, &mut *target, drive.size, stop, news)
}

/// Windows has no command that empties the cache of a whole drive, and answers "Incorrect function".
/// Some USB adapters don't know it either. That says nothing about the drive: every block was
/// written through at once, and afterwards everything is read back.
fn not_offered(e: &io::Error) -> bool {
    #[cfg(windows)]
    return matches!(e.raw_os_error(), Some(1 | 50)); // ERROR_INVALID_FUNCTION, ERROR_NOT_SUPPORTED
    #[cfg(unix)]
    return matches!(e.raw_os_error(), Some(libc::EINVAL | libc::EOPNOTSUPP));
}

fn copy(file: &mut std::fs::File, total: u64, target: &mut dyn Target, space: u64, stop: &AtomicBool, news: &mut dyn FnMut(News)) -> Result<(), String> {
    let broken = |step: &'static str| move |e: io::Error| format!("The USB drive stopped working while MaxOS was {step}. It may be worn out or was pulled out. The system says: {e}");
    let (mut buffer, mut back) = (Buffer::new(), Buffer::new());

    // The old table of contents goes first, at both ends, and the new one comes last.
    // An unfinished drive is therefore empty and never half a system.
    let zeros = &buffer.get()[..1 << 20];
    target.write_at(0, zeros).map_err(broken("written"))?;
    target.write_at((space & !4095) - (1 << 20), zeros).map_err(broken("written"))?;
    let mut offsets: Vec<u64> = (0..total).step_by(BLOCK).collect();
    offsets.rotate_left(1);
    let mut done = 0;
    for offset in &offsets {
        if stop.load(Ordering::Relaxed) {
            return Err("stopped".into());
        }
        let size = fill(file, *offset, buffer.get()).map_err(|e| format!("The MaxOS file can't be read: {e}"))?;
        target.write_at(*offset, &buffer.get()[..size]).map_err(broken("written"))?;
        done = (done + size as u64).min(total);
        news(News::Write { done, total });
    }
    target.finish().or_else(|e| if not_offered(&e) { Ok(()) } else { Err(broken("finished")(e)) })?;

    done = 0;
    offsets.rotate_right(1);
    for offset in &offsets {
        if stop.load(Ordering::Relaxed) {
            return Err("stopped".into());
        }
        let size = fill(file, *offset, buffer.get()).map_err(|e| format!("The MaxOS file can't be read: {e}"))?;
        target.read_at(*offset, &mut back.get()[..size]).map_err(broken("checked"))?;
        if buffer.get()[..size] != back.get()[..size] {
            return Err("The USB drive doesn't hold what was written to it. It is probably worn out. Please use another one.".into());
        }
        done = (done + size as u64).min(total);
        news(News::Check { done, total });
    }
    target.announce();
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A drive in memory that answers the command for its cache with this error
    struct Fake {
        memory: Vec<u8>,
        answer: Option<i32>,
        spoiled: bool,
        steps: Vec<&'static str>,
    }
    impl Target for Fake {
        fn write_at(&mut self, offset: u64, data: &[u8]) -> io::Result<()> {
            self.memory[offset as usize..][..data.len()].copy_from_slice(data);
            self.steps.push(if offset == 0 { "write first" } else { "write" });
            Ok(())
        }
        fn read_at(&mut self, offset: u64, data: &mut [u8]) -> io::Result<()> {
            data.copy_from_slice(&self.memory[offset as usize..][..data.len()]);
            data[0] ^= self.spoiled as u8;
            self.steps.push("read");
            Ok(())
        }
        fn finish(&mut self) -> io::Result<()> {
            self.steps.push("finish");
            self.answer.map_or(Ok(()), |n| Err(io::Error::from_raw_os_error(n)))
        }
        fn announce(&mut self) {
            self.steps.push("announce");
        }
    }

    const NOT_OFFERED: i32 = if cfg!(windows) { 1 } else { 22 };
    const BROKEN: i32 = if cfg!(windows) { 1117 } else { 5 };

    fn run(name: &str, answer: Option<i32>, spoiled: bool) -> (Result<(), String>, Fake, Vec<u8>) {
        let iso: Vec<u8> = (0..2 * BLOCK as u32 / 4 + 300).flat_map(|n| n.wrapping_mul(2654435761).to_le_bytes()).collect();
        let path = std::env::temp_dir().join(format!("maxos-usb-maker-{}-{name}", std::process::id()));
        std::fs::write(&path, &iso).unwrap();
        let mut file = std::fs::File::open(&path).unwrap();
        let mut fake = Fake { memory: vec![7; 5 * BLOCK], answer, spoiled, steps: Vec::new() };
        let space = fake.memory.len() as u64;
        let result = copy(&mut file, iso.len() as u64, &mut fake, space, &AtomicBool::new(false), &mut |_| ());
        drop(file);
        std::fs::remove_file(&path).unwrap();
        (result, fake, iso)
    }

    #[test]
    fn a_drive_without_the_command_for_its_cache_is_fine() {
        for answer in [None, Some(NOT_OFFERED)] {
            let (result, fake, iso) = run("fine", answer, false);
            assert_eq!(result, Ok(()));
            assert_eq!(fake.memory[..iso.len()], iso);
            // The table of contents comes last, then everything is read, and only then Windows may look
            assert_eq!(fake.steps, ["write first", "write", "write", "write", "write first", "finish", "read", "read", "read", "announce"]);
        }
    }

    #[test]
    fn a_broken_drive_is_reported() {
        let said = run("broken", Some(BROKEN), false).0.unwrap_err();
        assert!(said.starts_with("The USB drive stopped working while MaxOS was finished. It may be"), "{said}");
    }

    #[test]
    fn wrong_data_is_found() {
        let (result, fake, _) = run("spoiled", Some(NOT_OFFERED), true);
        assert!(result.unwrap_err().starts_with("The USB drive doesn't hold what was written to it."));
        assert!(!fake.steps.contains(&"announce"));
    }
}
