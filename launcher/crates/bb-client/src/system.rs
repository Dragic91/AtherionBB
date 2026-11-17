//! Windows integration: start with Windows (HKCU Run key, optional `--minimized`) and the system
//! facts for diagnostics (OS build, CPU, RAM, GPU + driver from the display class key).

use serde::Serialize;

use crate::error::{ClientError, Result};

pub const RUN_KEY: &str = "Software\\Microsoft\\Windows\\CurrentVersion\\Run";
pub const RUN_VALUE: &str = "Bronzebeard";

#[cfg(windows)]
fn wide(s: &str) -> Vec<u16> {
    s.encode_utf16().chain(Some(0)).collect()
}

/// Read a REG_SZ value (HKLM or HKCU).
#[cfg(windows)]
pub fn reg_string(hklm: bool, key: &str, value: &str) -> Option<String> {
    use windows_sys::Win32::System::Registry::{
        HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE, RRF_RT_REG_SZ, RegGetValueW,
    };
    let root = if hklm {
        HKEY_LOCAL_MACHINE
    } else {
        HKEY_CURRENT_USER
    };
    let (k, v) = (wide(key), wide(value));
    let mut buf = vec![0u16; 2048];
    let mut len = (buf.len() * 2) as u32;
    // SAFETY: buffers sized as declared; strings NUL-terminated.
    let rc = unsafe {
        RegGetValueW(
            root,
            k.as_ptr(),
            v.as_ptr(),
            RRF_RT_REG_SZ,
            std::ptr::null_mut(),
            buf.as_mut_ptr() as *mut _,
            &mut len,
        )
    };
    if rc != 0 {
        return None;
    }
    let n = (len as usize / 2).saturating_sub(1);
    Some(String::from_utf16_lossy(&buf[..n.min(buf.len())]))
}

#[cfg(not(windows))]
pub fn reg_string(_hklm: bool, _key: &str, _value: &str) -> Option<String> {
    None
}

/// The command line registered for autostart, if any.
#[cfg(windows)]
pub fn autostart_get() -> Option<String> {
    reg_string(false, RUN_KEY, RUN_VALUE)
}

/// Linux: `$XDG_CONFIG_HOME/autostart/atherion-launcher.desktop` (default `~/.config/autostart/`).
#[cfg(not(windows))]
fn autostart_file() -> Option<std::path::PathBuf> {
    let v = |k: &str| {
        std::env::var_os(k)
            .filter(|s| !s.is_empty())
            .map(std::path::PathBuf::from)
    };
    let base = v("XDG_CONFIG_HOME").or_else(|| v("HOME").map(|h| h.join(".config")))?;
    Some(base.join("autostart").join("atherion-launcher.desktop"))
}

/// Linux: the `Exec=` line of the XDG autostart entry, if any.
#[cfg(not(windows))]
pub fn autostart_get() -> Option<String> {
    let text = std::fs::read_to_string(autostart_file()?).ok()?;
    text.lines()
        .find_map(|l| l.strip_prefix("Exec="))
        .map(str::to_string)
}

/// The XDG autostart entry for `exe` (Desktop Entry spec: the path quoted, `"`, `` ` ``, `$`, `\` escaped).
pub fn autostart_desktop_entry(exe: &std::path::Path, minimized: bool) -> String {
    let mut q = String::from("\"");
    for c in exe.display().to_string().chars() {
        if matches!(c, '"' | '`' | '$' | '\\') {
            q.push('\\');
        }
        q.push(c);
    }
    q.push('"');
    format!(
        "[Desktop Entry]\nType=Application\nName=Atherion Launcher\nExec={q}{}\nX-GNOME-Autostart-enabled=true\nTerminal=false\n",
        if minimized { " --minimized" } else { "" }
    )
}

/// Enable / disable start with Windows for `exe` (`--minimized` when `minimized`).
#[cfg(windows)]
pub fn autostart_set(enabled: bool, exe: &std::path::Path, minimized: bool) -> Result<()> {
    use windows_sys::Win32::System::Registry::{
        HKEY_CURRENT_USER, REG_SZ, RegDeleteKeyValueW, RegSetKeyValueW,
    };
    let (k, v) = (wide(RUN_KEY), wide(RUN_VALUE));
    // SAFETY: NUL-terminated strings, data length in bytes incl. the terminator.
    let rc = unsafe {
        if enabled {
            let cmd = format!(
                "\"{}\"{}",
                exe.display(),
                if minimized { " --minimized" } else { "" }
            );
            let d = wide(&cmd);
            RegSetKeyValueW(
                HKEY_CURRENT_USER,
                k.as_ptr(),
                v.as_ptr(),
                REG_SZ,
                d.as_ptr() as *const _,
                (d.len() * 2) as u32,
            )
        } else {
            let r = RegDeleteKeyValueW(HKEY_CURRENT_USER, k.as_ptr(), v.as_ptr());
            if r == 2 { 0 } else { r } // ERROR_FILE_NOT_FOUND: already off
        }
    };
    if rc != 0 {
        return Err(ClientError::new(
            "autostart",
            format!("registry error {rc}"),
        ));
    }
    Ok(())
}

/// Linux: write / remove the XDG autostart entry (an AppImage: `$APPIMAGE`, the image itself, not the mount path).
#[cfg(not(windows))]
pub fn autostart_set(enabled: bool, exe: &std::path::Path, minimized: bool) -> Result<()> {
    let f = autostart_file()
        .ok_or_else(|| ClientError::new("autostart", "no HOME / XDG_CONFIG_HOME"))?;
    if !enabled {
        return match std::fs::remove_file(&f) {
            Err(e) if e.kind() != std::io::ErrorKind::NotFound => Err(ClientError::io(&f, e)),
            _ => Ok(()),
        };
    }
    let appimage = std::env::var_os("APPIMAGE").map(std::path::PathBuf::from);
    let exe = appimage.as_deref().unwrap_or(exe);
    crate::replace_file(&f, autostart_desktop_entry(exe, minimized).as_bytes())
}

/// Local wall-clock hour 0-23 (update schedule window).
#[cfg(windows)]
pub fn local_hour() -> u32 {
    // SAFETY: GetLocalTime fills the struct.
    unsafe {
        let mut st: windows_sys::Win32::Foundation::SYSTEMTIME = std::mem::zeroed();
        windows_sys::Win32::System::SystemInformation::GetLocalTime(&mut st);
        st.wHour as u32
    }
}
#[cfg(not(windows))]
pub fn local_hour() -> u32 {
    (time::OffsetDateTime::now_utc().hour()) as u32
}

#[derive(Debug, Clone, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct SystemInfo {
    pub os: String,
    pub os_build: String,
    pub cpu: String,
    pub logical_cpus: usize,
    pub ram_bytes: u64,
    pub gpus: Vec<String>,
}

#[cfg(windows)]
fn ram_bytes() -> u64 {
    use windows_sys::Win32::System::SystemInformation::{GlobalMemoryStatusEx, MEMORYSTATUSEX};
    // SAFETY: dwLength set as the API requires.
    unsafe {
        let mut m: MEMORYSTATUSEX = std::mem::zeroed();
        m.dwLength = std::mem::size_of::<MEMORYSTATUSEX>() as u32;
        if GlobalMemoryStatusEx(&mut m) != 0 {
            m.ullTotalPhys
        } else {
            0
        }
    }
}
#[cfg(not(windows))]
fn ram_bytes() -> u64 {
    // /proc/meminfo: "MemTotal:  16314560 kB"
    std::fs::read_to_string("/proc/meminfo")
        .ok()
        .and_then(|t| {
            t.lines()
                .find_map(|l| l.strip_prefix("MemTotal:"))
                .and_then(|v| v.trim().trim_end_matches("kB").trim().parse::<u64>().ok())
        })
        .map(|kb| kb * 1024)
        .unwrap_or(0)
}

/// Linux: distribution (`/etc/os-release` PRETTY_NAME), kernel, CPU model, RAM, GPUs (DRM vendor:device ids; the
/// names would need pciutils, not used).
#[cfg(not(windows))]
pub fn info() -> SystemInfo {
    let read = |p: &str| std::fs::read_to_string(p).unwrap_or_default();
    let os = read("/etc/os-release")
        .lines()
        .find_map(|l| l.strip_prefix("PRETTY_NAME="))
        .map(|v| v.trim_matches('"').to_string())
        .unwrap_or_else(|| std::env::consts::OS.into());
    let os_build = read("/proc/sys/kernel/osrelease").trim().to_string();
    let cpu = read("/proc/cpuinfo")
        .lines()
        .find_map(|l| {
            l.strip_prefix("model name")
                .and_then(|r| r.split_once(':'))
                .map(|(_, v)| v.trim().to_string())
        })
        .unwrap_or_default();
    let mut gpus = vec![];
    for i in 0..8 {
        let dev = format!("/sys/class/drm/card{i}/device");
        let (v, d) = (
            read(&format!("{dev}/vendor")),
            read(&format!("{dev}/device")),
        );
        if !v.is_empty() {
            let drv = std::fs::read_link(format!("{dev}/driver"))
                .ok()
                .and_then(|p| p.file_name().map(|n| n.to_string_lossy().to_string()))
                .unwrap_or_default();
            gpus.push(format!("PCI {}:{} (driver {drv})", v.trim(), d.trim()));
        }
    }
    SystemInfo {
        os,
        os_build,
        cpu,
        logical_cpus: std::thread::available_parallelism()
            .map(|n| n.get())
            .unwrap_or(1),
        ram_bytes: ram_bytes(),
        gpus,
    }
}

#[cfg(windows)]
pub fn info() -> SystemInfo {
    let nt = "SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion";
    let os = [
        reg_string(true, nt, "ProductName"),
        reg_string(true, nt, "DisplayVersion"),
    ]
    .into_iter()
    .flatten()
    .collect::<Vec<_>>()
    .join(" ");
    let os_build = [
        reg_string(true, nt, "CurrentBuild"),
        reg_string(true, nt, "UBR"),
    ]
    .into_iter()
    .flatten()
    .collect::<Vec<_>>()
    .join(".");
    let cpu = reg_string(
        true,
        "HARDWARE\\DESCRIPTION\\System\\CentralProcessor\\0",
        "ProcessorNameString",
    )
    .unwrap_or_default()
    .trim()
    .to_string();
    let class = "SYSTEM\\CurrentControlSet\\Control\\Class\\{4d36e968-e325-11ce-bfc1-08002be10318}";
    let gpus = (0..8)
        .filter_map(|i| {
            let k = format!("{class}\\{i:04}");
            let d = reg_string(true, &k, "DriverDesc")?;
            let v = reg_string(true, &k, "DriverVersion").unwrap_or_default();
            Some(format!("{d} (driver {v})"))
        })
        .collect();
    SystemInfo {
        os: if os.is_empty() {
            std::env::consts::OS.into()
        } else {
            os
        },
        os_build,
        cpu,
        logical_cpus: std::thread::available_parallelism()
            .map(|n| n.get())
            .unwrap_or(1),
        ram_bytes: ram_bytes(),
        gpus,
    }
}

#[cfg(all(test, windows))]
mod tests {
    #[test]
    fn system_info_has_os_and_ram() {
        let i = super::info();
        assert!(i.os.contains("Windows"), "{i:?}");
        assert!(i.ram_bytes > 0 && i.logical_cpus > 0);
    }

    #[test]
    fn autostart_round_trip_on_a_test_value() {
        // Uses the real Run key but only toggles our own value name; leaves the original state.
        let before = super::autostart_get();
        let exe = std::path::Path::new("C:\\Test\\Bronzebeard.exe");
        super::autostart_set(true, exe, true).unwrap();
        assert_eq!(
            super::autostart_get().as_deref(),
            Some("\"C:\\Test\\Bronzebeard.exe\" --minimized")
        );
        super::autostart_set(false, exe, false).unwrap();
        assert!(super::autostart_get().is_none());
        super::autostart_set(false, exe, false).unwrap();
        if let Some(b) = before {
            // restore whatever the real launcher had registered
            let p = b.trim_start_matches('"');
            let (exe, rest) = p.split_once('"').unwrap_or((p, ""));
            super::autostart_set(
                true,
                std::path::Path::new(exe),
                rest.contains("--minimized"),
            )
            .unwrap();
        }
    }
}

#[cfg(test)]
mod entry_tests {
    #[test]
    fn autostart_desktop_entry_quotes_the_path() {
        let e = super::autostart_desktop_entry(std::path::Path::new("/opt/A $x/Atherion"), true);
        assert!(
            e.contains("Exec=\"/opt/A \\$x/Atherion\" --minimized\n"),
            "{e}"
        );
        assert!(e.starts_with("[Desktop Entry]\n"));
        let e = super::autostart_desktop_entry(std::path::Path::new("/opt/Atherion"), false);
        assert!(e.contains("Exec=\"/opt/Atherion\"\n"), "{e}");
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn linux_system_info_has_ram_and_cpus() {
        let i = super::info();
        assert!(i.ram_bytes > 0 && i.logical_cpus > 0, "{i:?}");
    }
}
