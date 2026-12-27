#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::Duration;
use tauri::{Manager, RunEvent, State};

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

#[cfg(target_os = "windows")]
const CREATE_NO_WINDOW: u32 = 0x08000000;

struct BackendProcessState(Mutex<Option<Child>>);

fn resolve_api_python_dir() -> PathBuf {
    let mut candidates = vec![
        PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../api-python"),
    ];

    if let Ok(exe_path) = std::env::current_exe() {
        if let Some(exe_dir) = exe_path.parent() {
            candidates.push(exe_dir.join("api-python"));
            candidates.push(exe_dir.join("../api-python"));
        }
    }

    candidates.push(PathBuf::from("D:/Projects/DFrezzingController/api-python"));

    for path in candidates {
        if path.join("main.py").exists() {
            return path;
        }
    }

    PathBuf::from("api-python")
}

fn spawn_python_backend(api_dir: &PathBuf) -> Result<Child, String> {
    let venv_python = api_dir.join(".venv/Scripts/python.exe");
    let python_exe = if venv_python.exists() {
        venv_python
    } else {
        PathBuf::from("python")
    };

    let mut cmd = Command::new(python_exe);
    cmd.args([
        "-m",
        "uvicorn",
        "main:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8000",
    ])
    .current_dir(api_dir)
    .stdout(Stdio::null())
    .stderr(Stdio::null());

    #[cfg(target_os = "windows")]
    {
        cmd.creation_flags(CREATE_NO_WINDOW);
    }

    cmd.spawn()
        .map_err(|e| format!("Falha ao iniciar backend Python: {e}"))
}

fn stop_python_backend(state: &BackendProcessState) {
    if let Ok(mut guard) = state.0.lock() {
        if let Some(mut child) = guard.take() {
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

#[tauri::command]
fn get_backend_status(state: State<'_, BackendProcessState>) -> bool {
    if let Ok(mut guard) = state.0.lock() {
        if let Some(child) = guard.as_mut() {
            return matches!(child.try_wait(), Ok(None));
        }
    }
    false
}

fn main() {
    let api_dir = resolve_api_python_dir();
    let initial_child = match spawn_python_backend(&api_dir) {
        Ok(child) => Some(child),
        Err(err) => {
            eprintln!("{err}");
            None
        }
    };

    let app = tauri::Builder::default()
        .manage(BackendProcessState(Mutex::new(initial_child)))
        .invoke_handler(tauri::generate_handler![get_backend_status])
        .setup(|app| {
            let handle = app.handle().clone();
            std::thread::spawn(move || {
                std::thread::sleep(Duration::from_millis(600));
                let _ = handle.get_webview_window("main");
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("Erro ao construir aplicação Tauri");

    app.run(|app_handle, event| match event {
        RunEvent::ExitRequested { .. } | RunEvent::Exit => {
            let state = app_handle.state::<BackendProcessState>();
            stop_python_backend(&state);
        }
        _ => {}
    });
}