// SPDX-License-Identifier: GPL-3.0-or-later
//! Which USB drives are there, and opening one for writing.
use serde::{Deserialize, Serialize};
use std::io;

/// Writes and reads whole blocks at any place of a drive.
pub trait Target {
    fn write_at(&mut self, offset: u64, data: &[u8]) -> io::Result<()>;
    fn read_at(&mut self, offset: u64, data: &mut [u8]) -> io::Result<()>;
    /// Everything that was written leaves the caches
    fn finish(&mut self) -> io::Result<()>;
    /// The system looks at the drive anew. Only after everything was checked, because Windows may write to it then.
    fn announce(&mut self) {}
}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Drive {
    /// \\.\PhysicalDrive2 or /dev/sdb
    pub path: String,
    pub name: String,
    pub serial: String,
    pub size: u64,
    /// Drive letters or mount points, one for each partition ("" when it is not in use),
    /// and next to it the name the person gave it
    pub places: Vec<String>,
    pub labels: Vec<String>,
    pub used: u64,
    /// A flash drive, not a USB hard disk or SSD
    pub flash: bool,
    /// A file that stands in for a drive, for tests
    pub pretend: bool,
}

impl Drive {
    pub fn same(&self, other: &Drive) -> bool {
        self.path == other.path && self.size == other.size && self.serial == other.serial && self.name == other.name
    }
    /// "32 GB, E: Photos, 12 GB of files on it"
    pub fn note(&self) -> String {
        let mut parts = vec![size_text(self.size)];
        let names: Vec<String> = self
            .places
            .iter()
            .zip(&self.labels)
            .map(|(place, label)| [place.as_str(), label.as_str()].iter().filter(|w| !w.is_empty()).copied().collect::<Vec<_>>().join(" "))
            .filter(|name| !name.is_empty())
            .collect();
        if !names.is_empty() {
            parts.push(names.join(", "));
        }
        // How full it is can only be told while the system has it open
        if self.places.iter().any(|p| !p.is_empty()) {
            parts.push(if self.used > 50 << 20 { format!("{} of files on it", size_text(self.used)) } else { "nearly empty".into() });
        }
        parts.join("  ·  ")
    }
}

/// Counts like Windows does: 1 GB is 1024 MB
pub fn size_text(bytes: u64) -> String {
    let mut value = bytes as f64;
    let mut unit = 0;
    while value >= 1000.0 && unit < 4 {
        value /= 1024.0;
        unit += 1;
    }
    let name = ["bytes", "KB", "MB", "GB", "TB"][unit];
    if value < 9.95 && unit > 2 { format!("{value:.1} {name}") } else { format!("{value:.0} {name}") }
}

/// "SanDisk" + "SanDisk Ultra" is "SanDisk Ultra"
fn title(words: &[String]) -> String {
    let mut found = String::new();
    for word in words.iter().map(|w| w.trim()).filter(|w| !w.is_empty()) {
        found = if found.is_empty() || word.to_lowercase().starts_with(&found.to_lowercase()) { word.into() } else { format!("{found} {word}") };
    }
    if found.is_empty() { "USB drive".into() } else { found }
}

pub struct FileTarget(pub std::fs::File);

#[cfg(unix)]
impl Target for FileTarget {
    fn write_at(&mut self, offset: u64, data: &[u8]) -> io::Result<()> {
        std::os::unix::fs::FileExt::write_all_at(&self.0, data, offset)
    }
    fn read_at(&mut self, offset: u64, data: &mut [u8]) -> io::Result<()> {
        std::os::unix::fs::FileExt::read_exact_at(&self.0, data, offset)
    }
    fn finish(&mut self) -> io::Result<()> {
        self.0.sync_all()
    }
}

#[cfg(windows)]
impl Target for FileTarget {
    fn write_at(&mut self, offset: u64, data: &[u8]) -> io::Result<()> {
        let mut done = 0;
        while done < data.len() {
            match std::os::windows::fs::FileExt::seek_write(&self.0, &data[done..], offset + done as u64)? {
                0 => return Err(io::ErrorKind::WriteZero.into()),
                n => done += n,
            }
        }
        Ok(())
    }
    fn read_at(&mut self, offset: u64, data: &mut [u8]) -> io::Result<()> {
        let mut done = 0;
        while done < data.len() {
            match std::os::windows::fs::FileExt::seek_read(&self.0, &mut data[done..], offset + done as u64)? {
                0 => return Err(io::ErrorKind::UnexpectedEof.into()),
                n => done += n,
            }
        }
        Ok(())
    }
    fn finish(&mut self) -> io::Result<()> {
        self.0.sync_all()
    }
}

#[cfg(unix)]
pub use linux::{list, open};
#[cfg(windows)]
pub use windows::{list, open};

#[cfg(unix)]
mod linux {
    use super::*;
    use std::fs;
    use std::os::unix::fs::OpenOptionsExt;
    use std::path::Path;

    fn text(path: &str) -> String {
        fs::read_to_string(path).unwrap_or_default().trim().to_string()
    }

    /// Mounted partitions: device, place
    fn mounts() -> Vec<(String, String)> {
        text("/proc/mounts")
            .lines()
            .filter_map(|line| {
                let mut words = line.split(' ');
                Some((words.next()?.to_string(), words.next()?.replace("\\040", " ")))
            })
            .filter(|(device, _)| device.starts_with("/dev/"))
            .collect()
    }

    fn parts(name: &str) -> Vec<String> {
        let mut found: Vec<String> = fs::read_dir(format!("/sys/block/{name}"))
            .map(|d| d.flatten().map(|e| e.file_name().to_string_lossy().into_owned()).filter(|n| n.starts_with(name)).collect())
            .unwrap_or_default();
        found.sort();
        found
    }

    pub fn list() -> Vec<Drive> {
        let mounted = mounts();
        let mut found = Vec::new();
        for entry in fs::read_dir("/sys/block").into_iter().flatten().flatten() {
            let name = entry.file_name().to_string_lossy().into_owned();
            let real = fs::canonicalize(entry.path()).unwrap_or_default().to_string_lossy().into_owned();
            let usb = real.contains("/usb");
            let card = name.starts_with("mmcblk") && text(&format!("/sys/block/{name}/device/type")) == "SD";
            if !(name.starts_with("sd") && usb || card) || text(&format!("/sys/block/{name}/ro")) == "1" {
                continue;
            }
            let size = text(&format!("/sys/block/{name}/size")).parse::<u64>().unwrap_or(0) * 512;
            if size == 0 {
                continue; // a card reader without a card
            }
            let own = parts(&name);
            let here: Vec<&(String, String)> = mounted.iter().filter(|(device, _)| own.iter().any(|p| *device == format!("/dev/{p}")) || *device == format!("/dev/{name}")).collect();
            // Never the drive the running system lives on
            if here.iter().any(|(_, place)| ["/", "/usr", "/boot", "/boot/efi", "/home", "/run/live/medium", "/lib/live/mount/medium", "/cdrom"].contains(&place.as_str())) {
                continue;
            }
            let label = |device: &str| {
                fs::read_dir("/dev/disk/by-label")
                    .into_iter()
                    .flatten()
                    .flatten()
                    .find(|e| fs::canonicalize(e.path()).is_ok_and(|p| p == Path::new(device)))
                    .map(|e| e.file_name().to_string_lossy().replace("\\x20", " "))
                    .unwrap_or_default()
            };
            let used = here.iter().map(|(_, place)| used_space(place)).sum();
            let place = |device: &str| here.iter().find(|(d, _)| d == device).map(|(_, place)| place.clone()).unwrap_or_default();
            let devices: Vec<String> = if own.is_empty() { vec![format!("/dev/{name}")] } else { own.iter().map(|p| format!("/dev/{p}")).collect() };
            found.push(Drive {
                path: format!("/dev/{name}"),
                name: title(&["vendor", "model", "name"].map(|part| text(&format!("/sys/block/{name}/device/{part}")))),
                serial: serial(&real),
                size,
                places: devices.iter().map(|d| place(d)).collect(),
                labels: devices.iter().map(|d| if !place(d).is_empty() && place(d).ends_with(&label(d)) { String::new() } else { label(d) }).collect(),
                used,
                flash: card || text(&format!("/sys/block/{name}/removable")) == "1",
                pretend: false,
            });
        }
        found.sort_by(|a, b| a.path.cmp(&b.path));
        found
    }

    /// The serial number is with the USB device, some folders above the disk
    fn serial(real: &str) -> String {
        Path::new(real).ancestors().map(|p| text(&p.join("serial").to_string_lossy())).find(|s| !s.is_empty()).unwrap_or_default()
    }

    fn used_space(place: &str) -> u64 {
        let Ok(path) = std::ffi::CString::new(place) else { return 0 };
        unsafe {
            let mut info: libc::statvfs = std::mem::zeroed();
            if libc::statvfs(path.as_ptr(), &mut info) != 0 {
                return 0;
            }
            (info.f_blocks - info.f_bfree) as u64 * info.f_frsize as u64
        }
    }

    pub fn open(drive: &Drive) -> io::Result<Box<dyn Target>> {
        for (device, place) in mounts() {
            if device.starts_with(&drive.path) {
                let path = std::ffi::CString::new(place)?;
                if unsafe { libc::umount2(path.as_ptr(), 0) } != 0 {
                    return Err(io::Error::new(io::ErrorKind::ResourceBusy, "A program is still using files on this USB drive. Close it and try again."));
                }
            }
        }
        // O_EXCL: refused while anything on the drive is in use
        let open = |flags| fs::OpenOptions::new().read(true).write(true).custom_flags(flags).open(&drive.path);
        let file = open(libc::O_EXCL | libc::O_DIRECT).or_else(|_| open(libc::O_EXCL))?;
        Ok(Box::new(DiskTarget(FileTarget(file))))
    }

    struct DiskTarget(FileTarget);
    impl Target for DiskTarget {
        fn write_at(&mut self, offset: u64, data: &[u8]) -> io::Result<()> {
            self.0.write_at(offset, data)
        }
        fn read_at(&mut self, offset: u64, data: &mut [u8]) -> io::Result<()> {
            self.0.read_at(offset, data)
        }
        fn finish(&mut self) -> io::Result<()> {
            self.0.finish()
        }
        fn announce(&mut self) {
            use std::os::fd::AsRawFd;
            unsafe { libc::ioctl(self.0.0.as_raw_fd(), 0x125f) }; // BLKRRPART: read the partitions again
        }
    }
}

#[cfg(windows)]
mod windows {
    use super::*;
    use std::ffi::c_void;
    use std::mem::size_of;
    use std::ptr::{null, null_mut};
    use windows_sys::Win32::Foundation::{CloseHandle, GENERIC_READ, GENERIC_WRITE, HANDLE, INVALID_HANDLE_VALUE};
    use windows_sys::Win32::Storage::FileSystem::*;
    use windows_sys::Win32::System::IO::DeviceIoControl;
    use windows_sys::Win32::System::Ioctl::*;

    fn wide(text: &str) -> Vec<u16> {
        text.encode_utf16().chain([0]).collect()
    }

    struct Handle(HANDLE);
    impl Drop for Handle {
        fn drop(&mut self) {
            unsafe { CloseHandle(self.0) };
        }
    }
    impl Handle {
        fn open(path: &str, access: u32, flags: u32) -> io::Result<Handle> {
            let handle = unsafe { CreateFileW(wide(path).as_ptr(), access, FILE_SHARE_READ | FILE_SHARE_WRITE, null(), OPEN_EXISTING, flags, null_mut()) };
            if handle == INVALID_HANDLE_VALUE { Err(io::Error::last_os_error()) } else { Ok(Handle(handle)) }
        }
        fn control(&self, code: u32, input: &[u8], output: &mut [u8]) -> io::Result<u32> {
            let mut got = 0;
            let good = unsafe {
                DeviceIoControl(self.0, code, if input.is_empty() { null() } else { input.as_ptr() as *const c_void }, input.len() as u32,
                    if output.is_empty() { null_mut() } else { output.as_mut_ptr() as *mut c_void }, output.len() as u32, &mut got, null_mut())
            };
            if good == 0 { Err(io::Error::last_os_error()) } else { Ok(got) }
        }
        /// The number in \\.\PhysicalDriveN
        fn number(&self) -> Option<u32> {
            let mut answer = [0u8; size_of::<STORAGE_DEVICE_NUMBER>()];
            self.control(IOCTL_STORAGE_GET_DEVICE_NUMBER, &[], &mut answer).ok()?;
            let answer: STORAGE_DEVICE_NUMBER = unsafe { std::ptr::read_unaligned(answer.as_ptr() as *const _) };
            (answer.DeviceType == 7).then_some(answer.DeviceNumber) // FILE_DEVICE_DISK
        }
    }

    fn letters() -> Vec<(char, u32)> {
        let all = unsafe { GetLogicalDrives() };
        (0..26)
            .filter(|i| all & (1 << i) != 0)
            .map(|i| (b'A' + i as u8) as char)
            .filter(|c| unsafe { GetDriveTypeW(wide(&format!("{c}:\\")).as_ptr()) } != 4) // no network drives
            .filter_map(|c| Some((c, Handle::open(&format!("\\\\.\\{c}:"), 0, 0).ok()?.number()?)))
            .collect()
    }

    fn system_disk() -> Option<u32> {
        let mut folder = [0u16; 300];
        let length = unsafe { windows_sys::Win32::System::SystemInformation::GetWindowsDirectoryW(folder.as_mut_ptr(), 300) } as usize;
        let letter = char::from_u32(*folder[..length].first()? as u32)?;
        Handle::open(&format!("\\\\.\\{letter}:"), 0, 0).ok()?.number()
    }

    pub fn list() -> Vec<Drive> {
        let (letters, system) = (letters(), system_disk());
        let mut found = Vec::new();
        for n in 0..64u32 {
            if Some(n) == system {
                continue;
            }
            let path = format!("\\\\.\\PhysicalDrive{n}");
            // Asking needs no rights at all, only writing does
            let Ok(disk) = Handle::open(&path, 0, 0) else { continue };
            let query = STORAGE_PROPERTY_QUERY { PropertyId: StorageDeviceProperty, QueryType: PropertyStandardQuery, AdditionalParameters: [0] };
            let query = unsafe { std::slice::from_raw_parts(&query as *const _ as *const u8, size_of::<STORAGE_PROPERTY_QUERY>()) };
            let mut answer = vec![0u8; 2048];
            if disk.control(IOCTL_STORAGE_QUERY_PROPERTY, query, &mut answer).is_err() {
                continue;
            }
            let about: STORAGE_DEVICE_DESCRIPTOR = unsafe { std::ptr::read_unaligned(answer.as_ptr() as *const _) };
            if about.BusType != BusTypeUsb && about.BusType != BusTypeSd {
                continue;
            }
            let word = |offset: u32| {
                if offset == 0 || offset as usize >= answer.len() {
                    return String::new();
                }
                let rest = &answer[offset as usize..];
                String::from_utf8_lossy(&rest[..rest.iter().position(|b| *b == 0).unwrap_or(0)]).trim().to_string()
            };
            let mut shape = [0u8; 256];
            if disk.control(IOCTL_DISK_GET_DRIVE_GEOMETRY_EX, &[], &mut shape).is_err() {
                continue; // a card reader without a card
            }
            let shape: DISK_GEOMETRY_EX = unsafe { std::ptr::read_unaligned(shape.as_ptr() as *const _) };
            let (mut places, mut labels, mut used) = (Vec::new(), Vec::new(), 0);
            for (letter, _) in letters.iter().filter(|(_, disk)| *disk == n) {
                let root = wide(&format!("{letter}:\\"));
                let mut label = [0u16; 64];
                unsafe { GetVolumeInformationW(root.as_ptr(), label.as_mut_ptr(), 64, null_mut(), null_mut(), null_mut(), null_mut(), 0) };
                let (mut total, mut free) = (0u64, 0u64);
                unsafe { GetDiskFreeSpaceExW(root.as_ptr(), null_mut(), &mut total, &mut free) };
                used += total - free;
                places.push(format!("{letter}:"));
                labels.push(String::from_utf16_lossy(&label[..label.iter().position(|c| *c == 0).unwrap_or(0)]));
            }
            found.push(Drive {
                path,
                name: title(&[word(about.VendorIdOffset), word(about.ProductIdOffset)]),
                serial: word(about.SerialNumberOffset),
                size: shape.DiskSize as u64,
                places,
                labels,
                used,
                flash: about.RemovableMedia != 0 || about.BusType == BusTypeSd,
                pretend: false,
            });
        }
        found
    }

    /// The drive, and its volumes, which stay locked while it is written
    struct DiskTarget {
        disk: Handle,
        _volumes: Vec<Handle>,
    }

    pub fn open(drive: &Drive) -> io::Result<Box<dyn Target>> {
        let number: u32 = drive.path.trim_start_matches("\\\\.\\PhysicalDrive").parse().map_err(|_| io::Error::from(io::ErrorKind::InvalidInput))?;
        let mut volumes = Vec::new();
        let mut name = [0u16; 260];
        let search = unsafe { FindFirstVolumeW(name.as_mut_ptr(), 260) };
        if search != INVALID_HANDLE_VALUE {
            loop {
                let text = String::from_utf16_lossy(&name[..name.iter().position(|c| *c == 0).unwrap_or(0)]);
                let text = text.trim_end_matches('\\');
                if Handle::open(text, 0, 0).ok().and_then(|v| v.number()) == Some(number) {
                    let volume = Handle::open(text, GENERIC_READ | GENERIC_WRITE, 0)?;
                    let locked = (0..12).any(|round| {
                        if round > 0 {
                            std::thread::sleep(std::time::Duration::from_millis(250));
                        }
                        volume.control(FSCTL_LOCK_VOLUME, &[], &mut []).is_ok()
                    });
                    if !locked {
                        return Err(io::Error::new(io::ErrorKind::ResourceBusy, "A program is still using files on this USB drive. Close it and try again."));
                    }
                    volume.control(FSCTL_DISMOUNT_VOLUME, &[], &mut [])?;
                    volumes.push(volume);
                }
                if unsafe { FindNextVolumeW(search, name.as_mut_ptr(), 260) } == 0 {
                    break;
                }
            }
            unsafe { FindVolumeClose(search) };
        }
        let disk = Handle::open(&drive.path, GENERIC_READ | GENERIC_WRITE, FILE_FLAG_NO_BUFFERING | FILE_FLAG_WRITE_THROUGH)?;
        Ok(Box::new(DiskTarget { disk, _volumes: volumes }))
    }

    impl DiskTarget {
        fn seek(&self, offset: u64) -> io::Result<()> {
            if unsafe { SetFilePointerEx(self.disk.0, offset as i64, null_mut(), FILE_BEGIN) } == 0 { Err(io::Error::last_os_error()) } else { Ok(()) }
        }
    }
    impl Target for DiskTarget {
        fn write_at(&mut self, offset: u64, data: &[u8]) -> io::Result<()> {
            self.seek(offset)?;
            let mut done = 0;
            if unsafe { WriteFile(self.disk.0, data.as_ptr(), data.len() as u32, &mut done, null_mut()) } == 0 {
                return Err(io::Error::last_os_error());
            }
            if done as usize == data.len() { Ok(()) } else { Err(io::ErrorKind::WriteZero.into()) }
        }
        fn read_at(&mut self, offset: u64, data: &mut [u8]) -> io::Result<()> {
            self.seek(offset)?;
            let mut done = 0;
            if unsafe { ReadFile(self.disk.0, data.as_mut_ptr(), data.len() as u32, &mut done, null_mut()) } == 0 {
                return Err(io::Error::last_os_error());
            }
            if done as usize == data.len() { Ok(()) } else { Err(io::ErrorKind::UnexpectedEof.into()) }
        }
        fn finish(&mut self) -> io::Result<()> {
            if unsafe { FlushFileBuffers(self.disk.0) } == 0 {
                return Err(io::Error::last_os_error());
            }
            Ok(())
        }
        fn announce(&mut self) {
            let _ = self.disk.control(IOCTL_DISK_UPDATE_PROPERTIES, &[], &mut []);
        }
    }
}
