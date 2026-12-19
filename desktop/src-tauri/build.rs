fn main() {
    // The orb and the quick-type box (pages served by Kubo's server) call these two
    // commands; capabilities/remote.json lets them, and nothing else.
    tauri_build::try_build(
        tauri_build::Attributes::new()
            .app_manifest(tauri_build::AppManifest::new().commands(&["orb_layout", "quick_hide"])),
    )
    .expect("failed to run the Tauri build script");
}
