// SPDX-License-Identifier: GPL-3.0-or-later
//! Finds out what the newest version is and downloads it. An interrupted download
//! continues where it stopped, and the checksum shows that every byte is right.
use serde::Deserialize;
use sha2::{Digest, Sha256};
use std::fs;
use std::io::{Read, Seek, SeekFrom, Write};
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

/// latest.json, which the build writes next to the ISO
#[derive(Deserialize, Clone, Debug)]
pub struct Release {
    pub version: String,
    /// Full address, or a name next to latest.json
    pub file: String,
    pub size: u64,
    pub sha256: String,
    #[serde(skip)]
    pub from: String,
}

impl Release {
    fn address(&self) -> String {
        if self.file.contains("://") { self.file.clone() } else { format!("{}/{}", self.from.rsplit_once('/').map_or("", |p| p.0), self.file) }
    }
    fn name(&self) -> String {
        let name: String = self.file.rsplit('/').next().unwrap_or("MaxOS.iso").chars().filter(|c| c.is_ascii_alphanumeric() || "-_.".contains(*c)).collect();
        if name.ends_with(".iso") { name } else { "MaxOS.iso".into() }
    }
}

fn agent() -> ureq::Agent {
    ureq::Agent::config_builder()
        .timeout_connect(Some(Duration::from_secs(15)))
        .timeout_recv_response(Some(Duration::from_secs(30)))
        .http_status_as_error(true)
        .user_agent("MaxOS-USB-Maker")
        .build()
        .into()
}

pub fn latest(address: &str) -> Result<Release, String> {
    let text = agent().get(address).call().map_err(|e| e.to_string())?.body_mut().read_to_string().map_err(|e| e.to_string())?;
    let mut release: Release = serde_json::from_str(&text).map_err(|e| e.to_string())?;
    release.from = address.into();
    Ok(release)
}

/// Where downloads are kept, so that a second USB drive needs no second download
pub fn folder() -> PathBuf {
    let base = if cfg!(windows) {
        std::env::var_os("LOCALAPPDATA").map(PathBuf::from)
    } else {
        std::env::var_os("XDG_CACHE_HOME").map(PathBuf::from).or_else(|| std::env::var_os("HOME").map(|h| PathBuf::from(h).join(".cache")))
    };
    base.unwrap_or_else(std::env::temp_dir).join("MaxOS USB Maker")
}

fn checksum(path: &PathBuf, stop: &AtomicBool) -> Result<String, String> {
    let mut file = fs::File::open(path).map_err(|e| e.to_string())?;
    let (mut hasher, mut buffer) = (Sha256::new(), vec![0u8; 1 << 20]);
    loop {
        if stop.load(Ordering::Relaxed) {
            return Err("stopped".into());
        }
        match file.read(&mut buffer).map_err(|e| e.to_string())? {
            0 => break,
            n => hasher.update(&buffer[..n]),
        }
    }
    Ok(hasher.finalize().iter().map(|b| format!("{b:02x}")).collect())
}

pub fn download(release: &Release, stop: &AtomicBool, news: &mut dyn FnMut(u64, u64, bool)) -> Result<PathBuf, String> {
    let folder = folder();
    fs::create_dir_all(&folder).map_err(|e| format!("The download can't be stored: {e}"))?;
    let path = folder.join(release.name());
    if fs::metadata(&path).is_ok_and(|m| m.len() == release.size) {
        news(release.size, release.size, true);
        if checksum(&path, stop)?.eq_ignore_ascii_case(&release.sha256) {
            return Ok(path);
        }
        let _ = fs::remove_file(&path);
    }
    let part = path.with_extension("iso.part");
    let mut tries = 0;
    loop {
        let mut file = fs::OpenOptions::new().create(true).truncate(false).write(true).open(&part).map_err(|e| format!("The download can't be stored: {e}"))?;
        let mut done = file.metadata().map(|m| m.len()).unwrap_or(0);
        if done > release.size {
            file.set_len(0).map_err(|e| e.to_string())?;
            done = 0;
        }
        if done == release.size {
            break;
        }
        let before = done;
        let result = (|| -> Result<(), String> {
            let mut request = agent().get(&release.address());
            if done > 0 {
                request = request.header("Range", format!("bytes={done}-"));
            }
            let mut answer = request.call().map_err(|e| e.to_string())?;
            if answer.status() != 206 {
                done = 0; // the server starts from the beginning
                file.set_len(0).map_err(|e| e.to_string())?;
            }
            file.seek(SeekFrom::Start(done)).map_err(|e| e.to_string())?;
            let mut body = answer.body_mut().with_config().limit(u64::MAX).reader();
            let mut buffer = vec![0u8; 1 << 18];
            loop {
                if stop.load(Ordering::Relaxed) {
                    return Err("stopped".into());
                }
                let n = body.read(&mut buffer).map_err(|e| e.to_string())?;
                if n == 0 {
                    break;
                }
                file.write_all(&buffer[..n]).map_err(|e| format!("full:{e}"))?;
                done += n as u64;
                news(done, release.size, false);
            }
            if done < release.size { Err("The connection ended too early".into()) } else { Ok(()) }
        })();
        match result {
            Ok(()) => break,
            Err(e) if e == "stopped" => return Err(e),
            Err(e) if e.starts_with("full:") => return Err(format!("There is not enough free space for the download ({} needed).", crate::drives::size_text(release.size))),
            Err(e) => {
                // Try again as long as something still arrives
                tries = if done > before { 0 } else { tries + 1 };
                if tries >= 4 {
                    return Err(format!("The download stopped: {e}. Check the internet connection. It continues where it stopped."));
                }
                std::thread::sleep(Duration::from_secs(2));
            }
        }
    }
    news(release.size, release.size, true);
    if !checksum(&part, stop)?.eq_ignore_ascii_case(&release.sha256) {
        let _ = fs::remove_file(&part);
        return Err("The downloaded file is damaged. Please try again.".into());
    }
    fs::rename(&part, &path).map_err(|e| e.to_string())?;
    Ok(path)
}
