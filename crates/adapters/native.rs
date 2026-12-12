use super::*;
pub async fn command(p: &Project, dir: &Path, port: u16, auth: Option<&str>) -> Result<Command> {
    let mut c = Command::new(tool(p.engine()));
    let port = port.to_string();
    fs::write(
        dir.join("allocations.json"),
        serde_json::to_vec(&p.cfg.allocations()?)?,
    )?;
    if matches!(p.cfg.chain.as_str(), "near" | "sui" | "cosmos" | "polkadot") {
        let mut prepare = py_command(p, dir)?;
        prepare
            .args(["-m", "chainpit.prepare", &p.cfg.chain])
            .arg(tool(p.engine()));
        if let Some(seconds) = p.cfg.network.block_time {
            prepare.arg(seconds.to_string());
        }
        let init = prepare.current_dir(dir).output().await?;
        ensure!(
            init.status.success(),
            "Genesis setup failed: {}",
            String::from_utf8_lossy(&init.stderr)
        );
    }
    match p.cfg.chain.as_str() {
        "near" => {
            c.args([
                "--home",
                ".",
                "run",
                "--rpc-addr",
                &format!("127.0.0.1:{port}"),
                "--network-addr",
                &format!("127.0.0.1:{}", free()?),
            ]);
        }
        "sui" => {
            c.args([
                "start",
                "--network.config",
                "network",
                "--fullnode-rpc-port",
                &port,
            ]);
        }
        "polkadot" => {
            c.args([
                "--chain",
                "spec.json",
                "--tmp",
                "--validator",
                "--force-authoring",
                "--node-key",
                &hex::encode(rand::random::<[u8; 32]>()),
                "--alice",
                "--no-telemetry",
                "--no-mdns",
                "--no-prometheus",
                "--port",
                "0",
                "--rpc-port",
                &port,
            ]);
        }
        "cosmos" => {
            let api = free()?;
            fs::write(dir.join("api"), api.to_string())?;
            c.args([
                "start",
                "--home",
                ".",
                "--minimum-gas-prices",
                "0.001stake",
                "--pruning",
                "everything",
                "--rpc.laddr",
                &format!("tcp://127.0.0.1:{port}"),
                "--p2p.laddr",
                "tcp://127.0.0.1:0",
                "--grpc.address",
                &format!("127.0.0.1:{}", free()?),
                "--api.enable",
                "--api.address",
                &format!("tcp://127.0.0.1:{api}"),
                "--rpc.pprof_laddr",
                "127.0.0.1:0",
            ]);
        }
        "aptos" => {
            let ready = free()?;
            fs::write(dir.join("ready"), ready.to_string())?;
            let faucet = free()?;
            fs::write(dir.join("faucet"), faucet.to_string())?;
            let config = format!(
                "api:\n  address: 127.0.0.1:{port}\n\
                 admin_service:\n  port: {}\n\
                 inspection_service:\n  port: {}\n\
                 storage:\n  backup_service_address: 127.0.0.1:{}\n\
                 validator_network:\n  network_id: validator\n  mutual_authentication: true\n  listen_address: /ip4/127.0.0.1/tcp/{}\n\
                 full_node_networks:\n  - network_id: public\n    listen_address: /ip4/127.0.0.1/tcp/{}\n",
                free()?,
                free()?,
                free()?,
                free()?,
                free()?
            );
            fs::write(dir.join("node.yaml"), config)?;
            c.args([
                "node",
                "run-local-testnet",
                "--no-txn-stream",
                "--assume-yes",
                "--test-dir",
                "state",
                "--bind-to",
                "127.0.0.1",
                "--test-config-override",
                "node.yaml",
                "--ready-server-listen-port",
                &ready.to_string(),
                "--faucet-port",
                &faucet.to_string(),
            ]);
        }
        "ton" => {
            c.arg(crate::project::ton_bridge()?).arg(&port);
        }
        "solana" => {
            c.args([
                "start",
                "--offline",
                "--ci",
                "--no-deploy",
                "--host",
                "127.0.0.1",
                "--port",
                &port,
                "--tpu-quic-port",
                "0",
                "--ws-port",
                "0",
                "--block-production-mode",
                "transaction",
            ]);
            if let Some(file) = &p.cfg.network.fixture {
                c.arg("--snapshot")
                    .arg(p.root.join(file))
                    .arg("--strict-snapshot");
            }
        }
        "starknet" => {
            c.args([
                "--host",
                "127.0.0.1",
                "--port",
                &port,
                "--accounts",
                &p.cfg.accounts.len().to_string(),
                "--initial-balance",
                "0",
                "--seed",
                &rand::random::<u32>().to_string(),
            ]);
        }
        "bitcoin" => {
            let conf = dir.join("bitcoin.conf");
            fs::write(
                &conf,
                format!(
                    "regtest=1\nserver=1\nfallbackfee=0.0002\nlisten=0\ndnsseed=0\nrpcuser=chainpit\nrpcpassword={}\n[regtest]\nconnect=0\nrpcport={port}\n",
                    auth.unwrap()
                ),
            )?;
            c.arg(format!("-datadir={}", dir.display()));
        }
        _ => bail!("{} requires its native adapter runtime", p.cfg.chain),
    }
    Ok(c)
}
fn free() -> Result<u16> {
    Ok(std::net::TcpListener::bind("127.0.0.1:0")?
        .local_addr()?
        .port())
}
pub async fn ready(n: &Node) -> bool {
    let method = match n.chain.as_str() {
        "aptos" => {
            return n
                .client
                .get(format!(
                    "http://127.0.0.1:{}/",
                    fs::read_to_string(n.dir.path().join("ready")).unwrap_or_default()
                ))
                .send()
                .await
                .is_ok_and(|r| r.status().is_success());
        }
        "near" => "status",
        "cosmos" => {
            let api = fs::read_to_string(n.dir.path().join("api")).unwrap_or_default();
            return n
                .client
                .get(format!("http://127.0.0.1:{api}/cosmos/bank/v1beta1/supply"))
                .send()
                .await
                .is_ok_and(|r| r.status().is_success());
        }
        "sui" => "sui_getChainIdentifier",
        "polkadot" => "system_health",
        "evm" => "eth_chainId",
        "solana" => "getVersion",
        "ton" => "getMasterchainInfo",
        "bitcoin" => "getblockcount",
        "starknet" => "starknet_chainId",
        _ => return false,
    };
    n.rpc(method, json!([])).await.is_ok()
}
pub async fn setup(n: &Node, p: &Project) -> Result<Value> {
    let mut state = json!({"protocol":1,"rpc":n.url,"accounts":{},"published":{},"contracts":{},"config":p.cfg});
    match n.chain.as_str() {
        "aptos" => {
            state["accounts"] =
                json!({"player":{"address":"","key":""},"deployer":{"address":"","key":""}});
            state["faucet"] = json!(format!(
                "http://127.0.0.1:{}",
                fs::read_to_string(n.dir.path().join("faucet"))?
            ));
        }
        "ton" | "near" | "cosmos" | "sui" | "polkadot" => {
            let data: Value = serde_json::from_slice(&fs::read(n.dir.path().join("setup.json"))?)?;
            state["accounts"] = data["accounts"].clone();
            state["target"] = data["target"].clone();
            state["published"] = data["published"].clone();
            state["storage"] = data["storage"].clone();
            state["account_storage"] = data["account_storage"].clone();
            state["home"] = json!(n.dir.path());
            if n.chain == "cosmos" {
                state["balance_url"] = json!(format!(
                    "http://127.0.0.1:{}/cosmos/bank/v1beta1/balances/{}",
                    fs::read_to_string(n.dir.path().join("api"))?,
                    state["target"].as_str().context("target")?
                ));
            }
            if n.chain != "ton" {
                for (name, amount) in p.cfg.allocations()? {
                    let address = &state["accounts"][&name]["address"];
                    let observed = genesis_balance(n, &state, address).await?;
                    ensure!(
                        observed == amount.parse::<u128>()?,
                        "Funding mismatch for {name}. Expected {amount} base units, observed {observed}"
                    );
                }
            }
        }
        "starknet" => {
            let a = n
                .rpc(
                    "devnet_getPredeployedAccounts",
                    json!({"with_balance":false}),
                )
                .await?;
            for (i, (key, amount)) in p.cfg.allocations()?.iter().enumerate() {
                state["accounts"][key] =
                    json!({"address":a[i]["address"],"key":a[i]["private_key"]});
                let amount = amount.parse::<u128>()?;
                if amount > 0 {
                    #[derive(serde::Serialize)]
                    struct Mint<'a> {
                        address: &'a Value,
                        amount: u128,
                        unit: &'static str,
                    }
                    // Serialize u128 directly so large STRK amounts remain JSON integers.
                    #[derive(serde::Serialize)]
                    struct Request<'a> {
                        jsonrpc: &'static str,
                        id: u8,
                        method: &'static str,
                        params: Mint<'a>,
                    }
                    let reply = n
                        .client
                        .post(&n.url)
                        .json(&Request {
                            jsonrpc: "2.0",
                            id: 1,
                            method: "devnet_mint",
                            params: Mint {
                                address: &a[i]["address"],
                                amount,
                                unit: "FRI",
                            },
                        })
                        .send()
                        .await?
                        .error_for_status()?
                        .json::<Value>()
                        .await?;
                    ensure!(
                        reply["error"].is_null(),
                        "Starknet allocation failed for {key}: {}",
                        reply["error"]["message"]
                    );
                }
                ensure!(
                    stark_balance(n, &a[i]["address"]).await? == amount,
                    "Funding mismatch for {key}"
                );
            }
            state["target"] = state["accounts"]["deployer"]["address"].clone();
            state["published"]["Goal"] = json!("Transfer at least 1 STRK to the target account");
            state["call"] = json!({"contract_address":"0x04718f5a0fc34cc1af16a1cdee98ffb20c31f5cd61d6ab07201858f4287c938d","entry_point_selector":"0x2e4263afad30923c891518314c3c95dbe830a16874e8abc5777a9a20b54c76e","calldata":[state["target"]]});
            state["initial"] = json!(stark_balance(n, &state["target"]).await?.to_string());
        }
        "bitcoin" => {
            n.rpc("createwallet", json!(["player"])).await?;
            let player = n.rpc("getnewaddress", json!(["", "bech32"])).await?;
            let desc = n.rpc("listdescriptors", json!([true])).await?;
            n.rpc("unloadwallet", json!(["player"])).await?;
            n.rpc("createwallet", json!(["setup"])).await?;
            state["auth"] = json!(n.auth);
            let target = n.rpc("getnewaddress", json!([])).await?;
            let miner = n.rpc("getnewaddress", json!([])).await?;
            n.rpc("generatetoaddress", json!([101, miner])).await?;
            let sats = p.cfg.allocations()?["player"].parse::<u64>()?;
            let btc = format!("{}.{:08}", sats / 100_000_000, sats % 100_000_000);
            let txid = n.rpc("sendtoaddress", json!([player, btc])).await?;
            let tx = n.rpc("getrawtransaction", json!([txid, true])).await?;
            let output = tx["vout"]
                .as_array()
                .context("Missing regtest outputs")?
                .iter()
                .find(|v| v["scriptPubKey"]["address"] == player)
                .context("Missing player funding")?;
            ensure!(
                (output["value"].as_f64().context("BTC value")? * 1e8).round() as u64 == sats,
                "Player funding mismatch"
            );
            state["published"]["Funding transaction"] = txid.clone();
            state["published"]["Output index"] = json!(output["n"].to_string());
            n.rpc("generatetoaddress", json!([1, miner])).await?;
            state["receipts"] = json!([{"operation": "fund", "transaction": txid}]);
            let key = desc["descriptors"]
                .as_array()
                .context("descriptors")?
                .iter()
                .find(|v| {
                    v["internal"] == false
                        && v["desc"].as_str().is_some_and(|s| s.starts_with("wpkh("))
                })
                .context("bech32 descriptor")?;
            state["accounts"] = json!({"player":{"address":player,"key":key["desc"]},"deployer":{"address":miner,"key":""}});
            state["target"] = target;
            state["published"]["Goal"] = json!(
                "Send at least 0.01 regtest BTC to target. Check includes unconfirmed transactions."
            );
        }
        "solana" => {
            state["accounts"] =
                json!({"player":{"address":"","key":""},"deployer":{"address":"","key":""}});
        }
        _ => bail!("No deployment recipe for {}", n.chain),
    }
    if p.cfg.challenge.verify.is_some()
        && let Some(labels) = state["published"].as_object_mut()
    {
        labels.remove("Goal");
    }
    Ok(state)
}
async fn stark_balance(n: &Node, addr: &Value) -> Result<u128> {
    let val=n.rpc("starknet_call",json!([{"contract_address":"0x04718f5a0fc34cc1af16a1cdee98ffb20c31f5cd61d6ab07201858f4287c938d","entry_point_selector":"0x2e4263afad30923c891518314c3c95dbe830a16874e8abc5777a9a20b54c76e","calldata":[addr]},"latest"])).await?;
    Ok(u128::from_str_radix(
        val[0]
            .as_str()
            .context("STRK balance")?
            .trim_start_matches("0x"),
        16,
    )?)
}
async fn genesis_balance(n: &Node, state: &Value, address: &Value) -> Result<u128> {
    let target = address.as_str().context("Missing genesis address")?;
    match n.chain.as_str() {
        "near" => {
            let account = n
                .rpc(
                    "query",
                    json!({"request_type":"view_account","account_id":target,"finality":"final"}),
                )
                .await?;
            Ok(account["amount"].as_str().context("yoctoNEAR")?.parse()?)
        }
        "cosmos" => {
            let (base, _) = state["balance_url"]
                .as_str()
                .context("balances")?
                .rsplit_once('/')
                .context("bank endpoint")?;
            let balances = n
                .client
                .get(format!("{base}/{target}"))
                .send()
                .await?
                .error_for_status()?
                .json::<Value>()
                .await?;
            let coin = balances["balances"]
                .as_array()
                .context("bank")?
                .iter()
                .find(|v| v["denom"] == "stake");
            match coin {
                Some(value) => Ok(value["amount"].as_str().context("balance")?.parse()?),
                None => Ok(0),
            }
        }
        "sui" => Ok(
            n.rpc("suix_getBalance", json!([target])).await?["totalBalance"]
                .as_str()
                .context("mist")?
                .parse::<u128>()?,
        ),
        "polkadot" => {
            let key = if address == &state["target"] {
                &state["storage"]
            } else {
                &state["account_storage"][target]
            };
            let value = n.rpc("state_getStorage", json!([key])).await?;
            if value.is_null() {
                return Ok(0);
            }
            let bytes = hex::decode(
                value
                    .as_str()
                    .context("storage key")?
                    .trim_start_matches("0x"),
            )?;
            Ok(u128::from_le_bytes(
                bytes.get(16..32).context("account")?.try_into()?,
            ))
        }
        _ => bail!("Missing genesis balance reader"),
    }
}

pub async fn solved(n: &Node) -> Result<bool> {
    let target = &n.state["target"];
    match n.chain.as_str() {
        "near" | "cosmos" | "sui" | "polkadot" => {
            let balance = genesis_balance(n, &n.state, target).await?;
            let initial = || {
                n.state["allocations"]["deployer"]
                    .as_str()
                    .context("deployer allocation")?
                    .parse::<u128>()
                    .context("invalid deployer allocation")
            };
            Ok(match n.chain.as_str() {
                "near" => balance.saturating_sub(initial()?) >= 10u128.pow(24),
                "cosmos" => balance.saturating_sub(initial()?) >= 1_000_000,
                "sui" => balance >= 1_000_000_000,
                _ => balance >= 10u128.pow(12),
            })
        }
        "aptos" => {
            let res = n
                .client
                .get(format!(
                    "{}/v1/accounts/{}/balance/0x1::aptos_coin::AptosCoin",
                    n.url,
                    target.as_str().context("account")?
                ))
                .send()
                .await?;
            if res.status().as_u16() == 404 {
                return Ok(false);
            }
            let raw = res.error_for_status()?.text().await?;
            Ok(raw.trim_matches('"').parse::<u64>()? >= 1_000_000)
        }
        "ton" => Ok(n
            .rpc("getAddressBalance", json!({"address":target}))
            .await?
            .as_str()
            .context("TON amount")?
            .parse::<u128>()?
            >= 1_000_000_000),
        "bitcoin" => Ok(n
            .rpc("getreceivedbyaddress", json!([target, 0]))
            .await?
            .as_f64()
            .context("BTC amount")?
            >= 0.01),
        "solana" => Ok(n.rpc("getBalance", json!([target])).await?["value"]
            .as_u64()
            .context("lamports")?
            >= 1_000_000_000),
        "starknet" => Ok(stark_balance(n, target).await?
            >= n.state["initial"]
                .as_str()
                .context("initial")?
                .parse::<u128>()?
                + 10u128.pow(18)),
        _ => bail!("Missing completion recipe"),
    }
}
