// SPDX-License-Identifier: GPL-3.0-or-later
//! Writing to a drive needs the rights of an administrator. The window starts this same
//! program a second time with those rights, only for the writing. The two talk over a
//! connection inside the computer; a secret word shows that they belong together.
use crate::drives::{self, Drive};
use crate::write::{self, News};
use serde::{Deserialize, Serialize};
use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

#[derive(Serialize, Deserialize)]
struct Wish {
    iso: String,
    drive: Drive,
}

/// Runs with administrator rights: maxos-usb-maker --helper PORT WORD
pub fn serve(port: &str, word: &str) -> Result<(), Box<dyn std::error::Error>> {
    let mut stream = TcpStream::connect(("127.0.0.1", port.parse::<u16>()?))?;
    writeln!(stream, "{word}")?;
    let mut reader = BufReader::new(stream.try_clone()?);
    let mut line = String::new();
    reader.read_line(&mut line)?;
    let wish: Wish = serde_json::from_str(&line)?;
    // The window going away stops the writing
    let stop = Arc::new(AtomicBool::new(false));
    let flag = stop.clone();
    std::thread::spawn(move || {
        let mut line = String::new();
        let _ = reader.read_line(&mut line);
        flag.store(true, Ordering::Relaxed);
    });
    // Look again: it must be the same USB drive the person saw and agreed to erase
    let result = match drives::list().into_iter().find(|d| d.same(&wish.drive)) {
        Some(drive) => write::write(&wish.iso, &drive, &stop, &mut |news| send(&mut stream, &news)),
        None => Err("The USB drive is not there any more.".into()),
    };
    send(&mut stream, &match result {
        Ok(()) => News::Done,
        Err(message) => News::Failed { message },
    });
    Ok(())
}

fn send(stream: &mut TcpStream, news: &News) {
    let _ = writeln!(stream, "{}", serde_json::to_string(news).unwrap());
}

/// Called by the window: writes the file to the drive and reports what happens
pub fn write(iso: &str, drive: &Drive, stop: &AtomicBool, news: &mut dyn FnMut(News)) -> Result<(), String> {
    if drive.pretend {
        return write::write(iso, drive, stop, news);
    }
    let listener = TcpListener::bind("127.0.0.1:0").map_err(|e| e.to_string())?;
    let port = listener.local_addr().map_err(|e| e.to_string())?.port();
    let word = secret();
    let mut started = start_with_rights(port, &word)?;
    listener.set_nonblocking(true).map_err(|e| e.to_string())?;
    let since = Instant::now();
    let mut stream = loop {
        match listener.accept() {
            Ok((stream, _)) => {
                let _ = stream.set_nonblocking(false);
                let mut line = String::new();
                let mut reader = BufReader::new(stream.try_clone().map_err(|e| e.to_string())?);
                let _ = reader.read_line(&mut line);
                if line.trim() == word {
                    break (stream, reader);
                }
            }
            Err(_) => {
                if started.refused() {
                    return Err("stopped".into()); // the person said no to the question of the system
                }
                if stop.load(Ordering::Relaxed) || since.elapsed() > Duration::from_secs(180) {
                    return Err("stopped".into());
                }
                std::thread::sleep(Duration::from_millis(60));
            }
        }
    };
    let wish = Wish { iso: iso.into(), drive: drive.clone() };
    writeln!(stream.0, "{}", serde_json::to_string(&wish).unwrap()).map_err(|e| e.to_string())?;
    let mut line = String::new();
    loop {
        line.clear();
        if stream.1.read_line(&mut line).unwrap_or(0) == 0 {
            return Err("The writing stopped unexpectedly. Please try again.".into());
        }
        match serde_json::from_str::<News>(&line) {
            Ok(News::Done) => return Ok(()),
            Ok(News::Failed { message }) => return Err(message),
            Ok(other) => news(other),
            Err(_) => {}
        }
        if stop.load(Ordering::Relaxed) {
            return Err("stopped".into()); // closing the connection stops the other side
        }
    }
}

fn secret() -> String {
    use std::hash::{BuildHasher, Hasher};
    // Every RandomState has fresh random keys from the system
    (0..4).map(|n| {
        let mut hasher = std::collections::hash_map::RandomState::new().build_hasher();
        hasher.write_u64(n);
        format!("{:016x}", hasher.finish())
    }).collect()
}

fn own_path() -> Result<std::path::PathBuf, String> {
    // Inside an AppImage the program itself is not readable for the administrator
    match std::env::var_os("APPIMAGE") {
        Some(path) => Ok(path.into()),
        None => std::env::current_exe().map_err(|e| e.to_string()),
    }
}

#[cfg(unix)]
struct Started(std::process::Child);
#[cfg(unix)]
impl Started {
    fn refused(&mut self) -> bool {
        matches!(self.0.try_wait(), Ok(Some(_)))
    }
}
#[cfg(unix)]
fn start_with_rights(port: u16, word: &str) -> Result<Started, String> {
    let own = own_path()?;
    let mut command = if unsafe { libc::geteuid() } == 0 {
        std::process::Command::new(&own)
    } else {
        let mut pkexec = std::process::Command::new("pkexec");
        pkexec.arg(&own);
        pkexec
    };
    command.args(["--helper", &port.to_string(), word]);
    command.spawn().map(Started).map_err(|_| "This system has no pkexec to ask for permission. Start the USB Maker as administrator (root).".into())
}

#[cfg(windows)]
struct Started;
#[cfg(windows)]
impl Started {
    fn refused(&mut self) -> bool {
        false // ShellExecuteEx already told
    }
}
#[cfg(windows)]
fn start_with_rights(port: u16, word: &str) -> Result<Started, String> {
    use windows_sys::Win32::UI::Shell::{SHELLEXECUTEINFOW, ShellExecuteExW};
    let wide = |text: &str| text.encode_utf16().chain([0]).collect::<Vec<u16>>();
    let (verb, file, arguments) = (wide("runas"), wide(&own_path()?.to_string_lossy()), wide(&format!("--helper {port} {word}")));
    let mut wish: SHELLEXECUTEINFOW = unsafe { std::mem::zeroed() };
    wish.cbSize = std::mem::size_of::<SHELLEXECUTEINFOW>() as u32;
    wish.lpVerb = verb.as_ptr();
    wish.lpFile = file.as_ptr();
    wish.lpParameters = arguments.as_ptr();
    if unsafe { ShellExecuteExW(&mut wish) } == 0 {
        return Err("stopped".into()); // "No" in the question of Windows
    }
    Ok(Started)
}
