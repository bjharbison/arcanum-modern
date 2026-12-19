fn main() {
    let path = "../../source/src/ui/modern_version.h";
    println!("cargo:rerun-if-changed={path}");
    let header = std::fs::read_to_string(path).unwrap();
    let version = header
        .lines()
        .find(|line| line.starts_with("#define ARCANUM_RENAISSANCE_VERSION "))
        .unwrap()
        .split('"')
        .nth(1)
        .unwrap();
    println!("cargo:rustc-env=RENAISSANCE_VERSION={version}");

    // RENAISSANCE_UPDATES=off builds a launcher that never contacts GitHub
    // for updates. Any other value, or unset, keeps automatic updates.
    println!("cargo:rerun-if-env-changed=RENAISSANCE_UPDATES");
    println!("cargo:rustc-check-cfg=cfg(renaissance_no_updates)");
    let mode = std::env::var("RENAISSANCE_UPDATES").unwrap_or_default();
    match mode.to_ascii_lowercase().as_str() {
        "" | "on" => {}
        "off" => println!("cargo:rustc-cfg=renaissance_no_updates"),
        other => panic!("RENAISSANCE_UPDATES must be \"on\" or \"off\", not {other:?}"),
    }
}
