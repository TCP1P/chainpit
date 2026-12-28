use super::{Action, Value};

fn text(v: &Value) -> &str {
    v.as_str().unwrap_or("—")
}

pub fn print(action: &Action, value: &Value) {
    if matches!(
        action,
        Action::Play { .. } | Action::Connect { .. } | Action::Solve { .. }
    ) || value.get("solved").is_some()
        || value.get("active").is_some()
        || value.get("manual").is_some()
        || value.get("stopped").is_some()
    {
        for (label, key) in [
            ("Workspace", "workspace"),
            ("Challenge", "name"),
            ("Chain", "chain"),
            ("Objective", "objective"),
            ("Player", "address"),
            ("Target", "target"),
            ("Stage", "stage"),
        ] {
            if let Some(s) = value[key].as_str() {
                let safe: String = s.chars().filter(|c| !c.is_control()).collect();
                println!("{label:12} {safe}");
            }
        }
        if let Some(left) = value["remaining"].as_u64() {
            println!("Remaining    {}:{:02}", left / 60, left % 60);
        }
        if let Some(solved) = value["solved"].as_bool() {
            println!(
                "{}",
                if solved {
                    "Solved · verified by the server"
                } else {
                    "Unsolved"
                }
            );
            if solved && matches!(action, Action::Check | Action::Solve { .. }) {
                println!("Use challenge.flag() in chainpit shell to view your flag privately.");
            }
        }
        if value["stopped"] == true {
            println!("Player disconnected.");
        }
        if value["active"] == false {
            println!("No active instance. Run chainpit connect.");
        }
        for key in ["message", "next"] {
            if let Some(s) = value[key].as_str() {
                println!("{s}");
            }
        }
        return;
    }
    match action {
        Action::New { .. } | Action::Init { .. } => {
            let planned = value.get("planned");
            let files = planned.unwrap_or(&value["created"]).as_array().unwrap();
            if files.is_empty() {
                println!("Chainpit is already initialized.");
            } else {
                let verb = if planned.is_some() {
                    "Would add"
                } else {
                    "Created"
                };
                println!("{verb} {} files", files.len());
                for file in files {
                    println!("  {}", text(file));
                }
            }
            if let Some(next) = value["next"].as_str() {
                println!("\n{next}");
            }
        }
        Action::Check => {
            let checks = [
                ("configuration", "Configuration"),
                ("build", "Compilation"),
                ("deployment", "Deployment"),
                ("player", "Player account"),
                ("initial_state", "Initial state"),
                ("completion_interface", "Completion interface"),
                ("reset", "Environment reset"),
            ];
            let mut passed = 0;
            for (key, label) in checks {
                println!("{label:24} {}", text(&value[key]).to_uppercase());
                if value[key] != "not required" {
                    passed += 1;
                }
            }
            println!("\n{passed} passed · 0 failed");
        }
        Action::Status | Action::Reset => {
            let node = value.get("instance").unwrap_or(value);
            if let Some(error) = node["error"].as_str() {
                println!("{error}");
            } else if let Some(seconds) = node["ttl"].as_u64() {
                println!("{} · running · {seconds}s remaining", text(&node["chain"]));
                println!("Player  {}", text(&node["player"]["address"]));
                println!("Target  {}", text(&node["target"]));
                println!("Open the local page for connection details.");
            } else {
                println!("Instance {}", value["stage"].as_str().unwrap_or("stopped"));
            }
        }
        Action::Logs { receipts: true } => {
            let rows = value.as_array().expect("local receipt list");
            if rows.is_empty() {
                println!("No transaction receipts recorded for this instance.");
            }
            for row in rows {
                println!("{}  {}", text(&row["operation"]), text(&row["transaction"]));
                if let Some(address) = row["contract"].as_str() {
                    println!("  Contract  {address}");
                }
                if let Some(height) = row["block"].as_u64() {
                    println!("  Block     {height}");
                }
                if let Some(gas) = row["gas_used"].as_u64() {
                    println!("  Gas used  {gas}");
                }
            }
        }
        Action::Stop => println!("Stopping the local server."),
        Action::Test { .. } => println!("Tests passed."),
        Action::Build {
            export: Some(_), ..
        } => {
            println!(
                "Docker context ready\ndocker build -t {} \"{}\"",
                text(&value["image"]),
                text(&value["context"])
            );
        }
        Action::Build { .. } => {
            println!("Built {}\nRun docker compose up -d", text(&value["image"]))
        }
        Action::Doctor { .. } => {
            for (tool, path) in value.as_object().unwrap() {
                println!("{tool:24} {}", text(path));
            }
        }
        Action::Chains => {
            for row in value.as_array().unwrap() {
                println!(
                    "{:12} {:30} {}",
                    text(&row["chain"]),
                    text(&row["engine"]),
                    text(&row["status"])
                );
            }
        }
        Action::Bench => {
            println!("Instances    RSS MiB     CPU %    Disk KiB    Cleanup ms");
            for row in value["samples"].as_array().unwrap() {
                let count = row["instances"].as_u64().unwrap();
                if let Some(reason) = row["skipped"].as_str() {
                    println!("{count:9}    skipped ({reason})");
                    continue;
                }
                println!(
                    "{count:9} {:10.1} {:9.1} {:11.1} {:13}",
                    row["rss_bytes"].as_f64().unwrap() / 1048576.,
                    row["cpu_percent"].as_f64().unwrap(),
                    row["disk_bytes"].as_f64().unwrap() / 1024.,
                    row["cleanup_ms"].as_u64().unwrap()
                );
                if count > 0 {
                    println!("  Startup in ms  {}", row["startup_ms"]);
                }
            }
            if let Some(size) = value["image_bytes"].as_u64() {
                println!("Image  {:.1} MiB", size as f64 / 1048576.);
            }
            println!("Use --json for per-process samples.");
        }
        _ if value.is_string() => println!("{}", text(value)),
        _ => println!("{}", serde_json::to_string_pretty(value).unwrap()),
    }
}
