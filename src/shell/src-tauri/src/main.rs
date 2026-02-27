#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::process::{Child, Command};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};
use tauri::{Manager, WebviewUrl, WebviewWindowBuilder};
use tauri::window::Color;
use tauri_plugin_dialog::DialogExt;

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x08000000;

const FLASK_PORT: u16 = 5050;

fn find_free_port(start: u16) -> u16 {
    use std::net::TcpListener;
    for port in start..start + 100 {
        if TcpListener::bind(("127.0.0.1", port)).is_ok() {
            return port;
        }
    }
    start
}

fn flask_url(port: u16) -> String {
    format!("http://127.0.0.1:{}", port)
}

fn wait_for_flask(port: u16, timeout_secs: u64) -> bool {
    let url = flask_url(port);
    let deadline = Instant::now() + Duration::from_secs(timeout_secs);
    while Instant::now() < deadline {
        if reqwest::blocking::get(&url).is_ok() {
            return true;
        }
        thread::sleep(Duration::from_millis(50));
    }
    false
}

fn spawn_backend(port: u16, args: Vec<String>) -> Option<Child> {
    let exe_dir = std::env::current_exe()
        .ok()?
        .parent()?
        .to_path_buf();
    let backend = exe_dir.join("backend").join("PDFTableExtractor.exe");

    if !backend.exists() {
        eprintln!("Backend not found at: {}", backend.display());
        return None;
    }

    let mut cmd = Command::new(&backend);
    cmd.env("FLASK_PORT", port.to_string());
    for arg in &args {
        cmd.arg(arg);
    }

    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);

    match cmd.spawn() {
        Ok(child) => Some(child),
        Err(e) => { eprintln!("Failed to spawn backend: {}", e); None }
    }
}

/// Open a native file-picker, send the chosen path to Flask, return page info.
#[tauri::command]
async fn open_file(app: tauri::AppHandle) -> Result<serde_json::Value, String> {
    use tauri_plugin_dialog::FilePath;

    let (tx, rx) = std::sync::mpsc::channel::<Option<std::path::PathBuf>>();

    app.dialog()
        .file()
        .add_filter("PDF", &["pdf"])
        .pick_file(move |path| {
            let resolved = path.and_then(|p| match p {
                FilePath::Path(pb) => Some(pb),
                _ => None,
            });
            let _ = tx.send(resolved);
        });

    let path = rx.recv().map_err(|e| e.to_string())?
        .ok_or_else(|| "cancelled".to_string())?;

    let path_str = path.to_str().ok_or("invalid path")?.to_string();

    let port = *app.state::<u16>();
    let url = format!("http://127.0.0.1:{}/open-file", port);
    let client = reqwest::blocking::Client::new();
    let resp = client.post(&url)
        .json(&serde_json::json!({"path": path_str}))
        .send()
        .map_err(|e| e.to_string())?;

    resp.json::<serde_json::Value>().map_err(|e| e.to_string())
}

#[tauri::command]
async fn minimize_window(window: tauri::Window) -> Result<(), String> {
    window.minimize().map_err(|e| e.to_string())
}

#[tauri::command]
async fn toggle_maximize(window: tauri::Window) -> Result<(), String> {
    if window.is_maximized().map_err(|e| e.to_string())? {
        window.unmaximize().map_err(|e| e.to_string())
    } else {
        window.maximize().map_err(|e| e.to_string())
    }
}

#[tauri::command]
async fn close_window(window: tauri::Window) -> Result<(), String> {
    window.close().map_err(|e| e.to_string())
}

/// Show a native Save dialog, copy temp file to chosen destination.
#[tauri::command]
async fn save_file(app: tauri::AppHandle, src: String, default_name: String) -> Result<String, String> {
    use tauri_plugin_dialog::FilePath;

    let ext = std::path::Path::new(&default_name)
        .extension()
        .and_then(|e| e.to_str())
        .unwrap_or("*")
        .to_lowercase();

    let (filter_name, filter_ext): (&str, &str) = match ext.as_str() {
        "xlsx" => ("Excel", "xlsx"),
        "csv"  => ("CSV",   "csv"),
        _      => ("File",  "*"),
    };

    let (tx, rx) = std::sync::mpsc::channel::<Option<std::path::PathBuf>>();

    app.dialog()
        .file()
        .set_file_name(&default_name)
        .add_filter(filter_name, &[filter_ext])
        .save_file(move |path| {
            let resolved = path.and_then(|p| match p {
                FilePath::Path(pb) => Some(pb),
                _ => None,
            });
            let _ = tx.send(resolved);
        });

    let dest = rx.recv().map_err(|e| e.to_string())?
        .ok_or_else(|| "cancelled".to_string())?;

    std::fs::copy(&src, &dest).map_err(|e| e.to_string())?;
    let _ = std::fs::remove_file(&src);

    dest.to_str()
        .map(|s| s.to_string())
        .ok_or_else(|| "invalid path".to_string())
}

fn main() {
    let port = find_free_port(FLASK_PORT);
    let pass_args: Vec<String> = std::env::args().skip(1).collect();

    let child: Arc<Mutex<Option<Child>>> = Arc::new(Mutex::new(
        spawn_backend(port, pass_args)
    ));
    let child_cleanup = Arc::clone(&child);

    tauri::Builder::default()
        .manage(port)
        .plugin(tauri_plugin_dialog::init())
        .invoke_handler(tauri::generate_handler![open_file, save_file, minimize_window, toggle_maximize, close_window])
        .setup(move |app| {
            let window = WebviewWindowBuilder::new(
                app,
                "main",
                WebviewUrl::App("index.html".into()),
            )
            .title("PDF Table Extractor")
            .inner_size(1400.0, 900.0)
            .min_inner_size(1000.0, 700.0)
            .background_color(Color(15, 15, 17, 255))
            .decorations(false)
            .build()?;

            let window_handle = window.clone();
            thread::spawn(move || {
                if wait_for_flask(port, 30) {
                    // Navigate to app.html with port as query param
                    let _ = window_handle.eval(&format!(
                        "window.location.href = 'app.html?port={port}';"
                    ));
                } else {
                    let _ = window_handle.eval(
                        "document.body.innerHTML = '<div style=\"color:#ff5e5e;font-family:monospace;\
                        display:flex;align-items:center;justify-content:center;height:100vh\">\
                        Errore: il backend non si \u{00e8} avviato.</div>'"
                    );
                }
            });

            Ok(())
        })
        .on_window_event(move |_window, event| {
            if let tauri::WindowEvent::Destroyed = event {
                if let Ok(mut guard) = child_cleanup.lock() {
                    if let Some(ref mut c) = *guard {
                        let _ = c.kill();
                    }
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
