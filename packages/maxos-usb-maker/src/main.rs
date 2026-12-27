// SPDX-License-Identifier: GPL-3.0-or-later
//! MaxOS USB Maker: downloads MaxOS, or takes a file that is already there, and writes it
//! to a USB drive.
//!
//!   --iso FILE           use this file
//!   --manifest ADDRESS   where latest.json is
//! For tests:
//!   --pretend FILE       offer this file as if it were a USB drive, and no real one
//!   --pictures FOLDER    with --pretend: go through all steps and save a picture of each
//!   --list FILE          write the list of USB drives as JSON and end
#![windows_subsystem = "windows"]

mod download;
mod drives;
mod helper;
mod write;

use drives::{Drive, size_text};
use slint::{ComponentHandle, ModelRc, SharedString, VecModel, Weak};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use write::News;

slint::include_modules!();

const SMALLEST: u64 = 3_900_000_000; // a "4 GB" drive

#[derive(Default)]
struct State {
    all: Vec<Drive>,
    shown: Vec<Drive>,
    hard_disks: bool,
    file: Option<PathBuf>,
    release: Option<download::Release>,
    downloading: bool,
}

fn main() {
    let arguments: Vec<String> = std::env::args().skip(1).collect();
    let value = |name: &str| arguments.iter().position(|a| a == name).and_then(|i| arguments.get(i + 1)).cloned();
    if let Some(at) = arguments.iter().position(|a| a == "--helper") {
        let (Some(port), Some(word)) = (arguments.get(at + 1), arguments.get(at + 2)) else { std::process::exit(2) };
        std::process::exit(helper::serve(port, word).is_err() as i32);
    }
    if let Some(file) = value("--list") {
        let text = serde_json::to_string_pretty(&drives::list()).unwrap();
        std::process::exit(std::fs::write(file, text).is_err() as i32);
    }

    let state = Arc::new(Mutex::new(State::default()));
    let stop = Arc::new(AtomicBool::new(false));
    let _ = slint::set_xdg_app_id("org.maxos.UsbMaker");
    let app = App::new().expect("The window can't be opened");
    app.set_windows(cfg!(windows));
    {
        use slint::winit_030::{WinitWindowAccessor, winit::window::Theme};
        let window = app.as_weak();
        let _ = slint::invoke_from_event_loop(move || {
            if let Some(app) = window.upgrade() {
                app.window().with_winit_window(|w| w.set_theme(Some(Theme::Dark)));
            }
        });
    }

    // What to write: a given file, one that lies around, or the newest version
    let given = value("--iso").map(PathBuf::from).or_else(near_file);
    take_file(&app, &state, given);
    let manifest = value("--manifest").or_else(|| option_env!("MAXOS_MANIFEST_URL").map(str::to_string)).filter(|a| !a.is_empty());
    if let Some(address) = manifest {
        let (state, window) = (state.clone(), app.as_weak());
        std::thread::spawn(move || {
            let found = download::latest(&address);
            let _ = window.upgrade_in_event_loop(move |app| {
                let Ok(release) = found else { return };
                app.set_version(format!("Download MaxOS {}, {}", release.version, size_text(release.size)).into());
                app.set_can_download(true);
                let mut state = state.lock().unwrap();
                state.downloading = state.file.is_none();
                app.set_downloading(state.downloading);
                state.release = Some(release);
            });
        });
    }

    // The list of drives keeps itself up to date
    let pretend = value("--pretend");
    {
        let (state, window) = (state.clone(), app.as_weak());
        std::thread::spawn(move || {
            loop {
                let mut found = if pretend.is_some() { Vec::new() } else { drives::list() };
                if let Some(path) = &pretend {
                    let size = std::fs::metadata(path).map(|m| m.len()).unwrap_or(0);
                    found.push(Drive { path: path.clone(), name: "SanDisk Ultra".into(), serial: "TEST".into(), size, places: vec![if cfg!(windows) { "E:".into() } else { "/media/PHOTOS".into() }], labels: vec!["PHOTOS".into()], used: size / 9, flash: true, pretend: true });
                }
                let state = state.clone();
                if window.upgrade_in_event_loop(move |app| show_drives(&app, &state, found)).is_err() {
                    break;
                }
                std::thread::sleep(Duration::from_millis(1500));
            }
        });
    }

    {
        let (state, window) = (state.clone(), app.as_weak());
        app.on_use_download(move || {
            state.lock().unwrap().downloading = true;
            window.unwrap().set_downloading(true);
        });
    }
    {
        let (state, window) = (state.clone(), app.as_weak());
        app.on_use_file(move || {
            let (state, window) = (state.clone(), window.clone());
            // The dialog of the system runs beside the window, so it doesn't freeze
            std::thread::spawn(move || {
                let picked = rfd::FileDialog::new().set_title("Choose the MaxOS file").add_filter("MaxOS (.iso)", &["iso"]).pick_file();
                let _ = window.upgrade_in_event_loop(move |app| {
                    if picked.is_some() || state.lock().unwrap().file.is_some() {
                        let file = picked.or_else(|| state.lock().unwrap().file.clone());
                        take_file(&app, &state, file);
                    }
                });
            });
        });
    }
    {
        let (state, window) = (state.clone(), app.as_weak());
        app.on_show_hard_disks(move |on| {
            let app = window.unwrap();
            let all = {
                let mut state = state.lock().unwrap();
                state.hard_disks = on;
                state.all.clone()
            };
            app.set_hard_disks(on);
            show_drives(&app, &state, all);
        });
    }
    {
        let (state, stop, window) = (state.clone(), stop.clone(), app.as_weak());
        app.on_begin(move || {
            let app = window.unwrap();
            let guard = state.lock().unwrap();
            let Some(drive) = guard.shown.get(app.get_chosen() as usize).cloned() else { return };
            let source = if guard.downloading { None } else { guard.file.clone() };
            let release = guard.release.clone();
            drop(guard);
            stop.store(false, Ordering::Relaxed);
            app.set_part(0.0);
            app.set_step("Getting ready…".into());
            app.set_detail("".into());
            app.set_page("work".into());
            let (stop, window) = (stop.clone(), window.clone());
            std::thread::spawn(move || {
                let result = work(source, release, &drive, &stop, &window);
                let _ = window.upgrade_in_event_loop(move |app| match result {
                    Ok(()) => app.set_page("done".into()),
                    Err(message) if message == "stopped" => app.set_page("choose".into()),
                    Err(message) => {
                        let (first, rest) = message.split_once(". ").map_or((message.as_str(), ""), |(a, b)| (a, b));
                        app.set_message(first.trim_end_matches('.').into());
                        app.set_advice(rest.into());
                        app.set_page("failed".into());
                    }
                });
            });
        });
    }
    {
        let stop = stop.clone();
        app.on_stop(move || stop.store(true, Ordering::Relaxed));
    }
    {
        let window = app.as_weak();
        app.on_again(move || window.unwrap().set_page("choose".into()));
    }
    app.on_quit(|| {
        let _ = slint::quit_event_loop();
    });
    if let (Some(folder), Some(_)) = (value("--pictures"), value("--pretend")) {
        pictures(app.as_weak(), PathBuf::from(folder));
    }
    let _ = app.run();
    stop.store(true, Ordering::Relaxed);
}

/// A MaxOS file next to the program or in the download folder
fn near_file() -> Option<PathBuf> {
    let mut places = Vec::new();
    if let Ok(own) = std::env::current_exe() {
        places.extend(own.parent().map(Path::to_path_buf));
    }
    if let Some(home) = std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }) {
        places.push(PathBuf::from(home).join("Downloads"));
    }
    let mut found: Vec<PathBuf> = places.iter().filter_map(|p| std::fs::read_dir(p).ok()).flatten().flatten().map(|e| e.path()).filter(|p| p.file_name().is_some_and(|n| n.to_string_lossy().starts_with("MaxOS-") && n.to_string_lossy().ends_with(".iso"))).collect();
    found.sort_by_key(|p| std::fs::metadata(p).and_then(|m| m.modified()).ok());
    found.pop()
}

/// Is it a file a computer can start from? ISO 9660 with a boot sector, as MaxOS has
fn looks_right(path: &Path) -> bool {
    use std::io::{Read, Seek, SeekFrom};
    let Ok(mut file) = std::fs::File::open(path) else { return false };
    let (mut first, mut volume) = ([0u8; 512], [0u8; 6]);
    file.read_exact(&mut first).is_ok() && file.seek(SeekFrom::Start(0x8000)).is_ok() && file.read_exact(&mut volume).is_ok() && first[510..] == [0x55, 0xaa] && &volume[1..] == b"CD001"
}

fn take_file(app: &App, state: &Arc<Mutex<State>>, file: Option<PathBuf>) {
    let mut state = state.lock().unwrap();
    match file {
        Some(path) if looks_right(&path) => {
            let size = std::fs::metadata(&path).map(|m| m.len()).unwrap_or(0);
            app.set_file_title(path.file_name().unwrap_or_default().to_string_lossy().as_ref().into());
            app.set_file_note(format!("{}, in {}", size_text(size), path.parent().unwrap_or(Path::new("")).display()).into());
            app.set_source_ready(true);
            app.set_downloading(false);
            state.downloading = false;
            state.file = Some(path);
        }
        Some(path) => {
            app.set_file_title("Use a MaxOS file on this computer".into());
            app.set_file_note(format!("{} is not a MaxOS file, or it is incomplete", path.file_name().unwrap_or_default().to_string_lossy()).into());
            app.set_source_ready(false);
            state.file = None;
        }
        None => {
            app.set_file_title("Use a MaxOS file on this computer".into());
            app.set_file_note("Choose the .iso file you already have".into());
        }
    }
}

fn show_drives(app: &App, state: &Arc<Mutex<State>>, found: Vec<Drive>) {
    if app.get_page() != "choose" {
        return;
    }
    let mut state = state.lock().unwrap();
    let hard_disks = state.hard_disks;
    let shown: Vec<Drive> = found.iter().filter(|d| d.size >= SMALLEST && (d.flash || hard_disks)).cloned().collect();
    app.set_has_hard_disks(found.iter().any(|d| !d.flash && d.size >= SMALLEST));
    state.all = found;
    if shown == state.shown {
        return;
    }
    // The same drive stays chosen, wherever it is in the list now
    let chosen = state.shown.get(app.get_chosen() as usize).and_then(|old| shown.iter().position(|d| d.same(old)));
    if chosen.is_none() {
        app.set_asking(false);
    }
    let items: Vec<DriveItem> = shown.iter().map(|d| DriveItem { name: d.name.as_str().into(), note: d.note().into() }).collect();
    app.set_drives(ModelRc::new(VecModel::from(items)));
    app.set_chosen(chosen.map_or(-1, |i| i as i32));
    state.shown = shown;
}

/// Turns numbers into "812 MB of 1.8 GB, about 3 minutes left"
struct Pace {
    since: Instant,
    from: u64,
    shown: Instant,
}
impl Pace {
    fn new() -> Self {
        Pace { since: Instant::now(), from: 0, shown: Instant::now() - Duration::from_secs(9) }
    }
    fn tell(&mut self, window: &Weak<App>, step: &'static str, done: u64, total: u64, part: (f32, f32)) {
        if self.from == 0 {
            self.from = done.max(1);
            self.since = Instant::now();
        }
        if self.shown.elapsed() < Duration::from_millis(120) && done < total {
            return;
        }
        self.shown = Instant::now();
        let seconds = self.since.elapsed().as_secs_f64();
        let mut detail = format!("{} of {}", size_text(done), size_text(total));
        if seconds > 3.0 && done > self.from && done < total {
            let left = (total - done) as f64 / ((done - self.from) as f64 / seconds);
            detail += &if left > 90.0 { format!(", about {:.0} minutes left", left / 60.0) } else { format!(", {left:.0} seconds left") };
        }
        let value = part.0 + (part.1 - part.0) * done as f32 / total.max(1) as f32;
        let _ = window.upgrade_in_event_loop(move |app| {
            app.set_step(step.into());
            app.set_detail(detail.into());
            app.set_part(value);
        });
    }
}

fn work(file: Option<PathBuf>, release: Option<download::Release>, drive: &Drive, stop: &AtomicBool, window: &Weak<App>) -> Result<(), String> {
    let mut start = 0.0;
    let iso = match file {
        Some(path) => path,
        None => {
            let release = release.ok_or("There is nothing to download")?;
            start = 0.5;
            let mut pace = Pace::new();
            download::download(&release, stop, &mut |done, total, checking| {
                if checking {
                    say(window, "Checking the download…", "");
                } else {
                    pace.tell(window, "Downloading MaxOS…", done, total, (0.0, 0.5));
                }
            })?
        }
    };
    say(window, "Waiting for your permission…", "Writing to a USB drive needs the rights of an administrator.");
    let middle = start + (1.0 - start) * 0.75;
    let (mut writing, mut checking) = (Pace::new(), Pace::new());
    helper::write(&iso.to_string_lossy(), drive, stop, &mut |news| match news {
        News::Write { done, total } if done >= total => say(window, "Finishing the writing…", "This can take a moment. Please leave the USB drive in."),
        News::Write { done, total } => writing.tell(window, "Writing MaxOS to the USB drive…", done, total, (start, middle)),
        News::Check { done, total } => checking.tell(window, "Checking the USB drive…", done, total, (middle, 1.0)),
        _ => {}
    })
}

fn say(window: &Weak<App>, step: &'static str, detail: &'static str) {
    let _ = window.upgrade_in_event_loop(move |app| {
        app.set_step(step.into());
        app.set_detail(SharedString::from(detail));
    });
}

/// Clicks through all steps with the pretend drive and keeps a picture of each
fn pictures(window: Weak<App>, folder: PathBuf) {
    std::thread::spawn(move || {
        let _ = std::fs::create_dir_all(&folder);
        let snap = |name: &str| {
            let path = folder.join(format!("{name}.ppm"));
            let (tell, wait) = std::sync::mpsc::channel();
            let _ = window.upgrade_in_event_loop(move |app| {
                if let Ok(picture) = app.window().take_snapshot() {
                    let mut data = format!("P6\n{} {}\n255\n", picture.width(), picture.height()).into_bytes();
                    data.extend(picture.as_slice().iter().flat_map(|p| [p.r, p.g, p.b]));
                    let _ = std::fs::write(path, data);
                }
                let _ = tell.send(());
            });
            let _ = wait.recv_timeout(Duration::from_secs(10));
        };
        let act = |what: fn(&App)| {
            let _ = window.upgrade_in_event_loop(move |app| what(&app));
            std::thread::sleep(Duration::from_millis(500));
        };
        std::thread::sleep(Duration::from_millis(3000));
        snap("1-choose");
        act(|app| {
            let last = slint::Model::row_count(&app.get_drives()) as i32 - 1;
            app.set_chosen(last);
        });
        snap("2-chosen");
        act(|app| app.set_asking(true));
        snap("3-question");
        act(|app| {
            app.set_asking(false);
            app.invoke_begin();
        });
        let since = Instant::now();
        let (mut n, mut last) = (0, Instant::now());
        loop {
            std::thread::sleep(Duration::from_millis(200));
            let (tell, wait) = std::sync::mpsc::channel();
            let _ = window.upgrade_in_event_loop(move |app| {
                let _ = tell.send(app.get_page().to_string());
            });
            let page = wait.recv_timeout(Duration::from_secs(10)).unwrap_or_default();
            if page != "work" || since.elapsed() > Duration::from_secs(900) {
                snap(&format!("5-{page}"));
                break;
            }
            if n < 9 && last.elapsed() > Duration::from_millis(1600) {
                last = Instant::now();
                n += 1;
                snap(&format!("4-work{n}"));
            }
        }
        let _ = slint::quit_event_loop();
    });
}
