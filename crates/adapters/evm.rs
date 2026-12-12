use super::*;
use crate::config::amount;
use sha3::{Digest, Keccak256};

pub fn command(p: &Project, dir: &Path, port: u16) -> Command {
    let mut cmd = Command::new(tool("anvil"));
    cmd.args([
        "--silent",
        "--no-cors",
        "--host",
        "127.0.0.1",
        "--port",
        &port.to_string(),
        "--mnemonic-random",
        "--accounts",
        &p.cfg.accounts.len().to_string(),
        "--balance",
        "0",
        "--chain-id",
        &p.cfg.network.chain_id.unwrap().to_string(),
        "--threads",
        "1",
        "--config-out",
    ])
    .arg(dir.join("accounts.json"));
    if let Some(h) = &p.cfg.network.hardfork {
        cmd.args(["--hardfork", h]);
    }
    if let Some(t) = p.cfg.network.block_time {
        cmd.args(["--block-time", &t.to_string()]);
    }
    if let Some(f) = &p.cfg.network.fixture {
        cmd.arg("--load-state").arg(p.root.join(f));
    }
    cmd
}

pub async fn setup(n: &Node, p: &Project, out: &Path) -> Result<Value> {
    let data: Value = serde_json::from_slice(&fs::read(n.dir.path().join("accounts.json"))?)?;
    let mut accounts = json!({});
    for (i, (name, alloc)) in p.cfg.accounts.iter().enumerate() {
        let address = &data["available_accounts"][i];
        let balance = format!("0x{:x}", amount(&alloc.balance)?);
        n.rpc("anvil_setBalance", json!([address, balance])).await?;
        let read = n.rpc("eth_getBalance", json!([address, "latest"])).await?;
        ensure!(read == balance, "Funding mismatch for {name}");
        accounts[name] = json!({"address":address,"key":data["private_keys"][i]});
    }
    let mut state = json!({"protocol":1,"config":p.cfg,"rpc":n.url,"accounts":accounts,"contracts":{},"published":{},"out":out});
    if p.cfg.challenge.deploy.is_none() {
        let name = p.cfg.challenge.contract.as_ref().unwrap();
        let files = fs::read_dir(out)?
            .flatten()
            .map(|f| f.path().join(format!("{name}.json")))
            .filter(|f| f.is_file())
            .collect::<Vec<_>>();
        ensure!(
            files.len() == 1,
            "Expected one compiled {name} contract in {}",
            out.display()
        );
        let artifact: Value = serde_json::from_slice(&fs::read(&files[0])?)?;
        let bytecode = artifact["bytecode"]["object"]
            .as_str()
            .context("Missing bytecode")?;
        let hash = n
            .rpc(
                "eth_sendTransaction",
                json!([{"from":state["accounts"]["deployer"]["address"],"data":bytecode}]),
            )
            .await
            .context("No-argument deployment failed. Use deploy.py for constructor arguments.")?;
        loop {
            let receipt = n.rpc("eth_getTransactionReceipt", json!([hash])).await?;
            if !receipt.is_null() {
                ensure!(receipt["status"] == "0x1", "Deployment reverted");
                state["target"] = receipt["contractAddress"].clone();
                let quantity = |key: &str| -> Result<u64> {
                    let value = receipt[key].as_str().context("Missing receipt quantity")?;
                    Ok(u64::from_str_radix(value.trim_start_matches("0x"), 16)?)
                };
                state["receipts"] = json!([{
                    "operation":"deploy", "transaction":hash, "contract":state["target"],
                    "block":quantity("blockNumber")?, "gas_used":quantity("gasUsed")?
                }]);
                state["contracts"][name] = json!({"address":state["target"],"abi":artifact["abi"]});
                break;
            }
            tokio::time::sleep(Duration::from_millis(120)).await;
        }
    }
    Ok(state)
}
pub async fn solved(n: &Node) -> Result<bool> {
    let check = n.state["config"]["challenge"]["check"]
        .as_str()
        .context("check")?;
    let data = format!(
        "0x{}",
        hex::encode(&Keccak256::digest(check.as_bytes())[..4])
    );
    let val = n
        .rpc(
            "eth_call",
            json!([{"to":n.state["target"],"data":data},"latest"]),
        )
        .await?;
    if val == format!("0x{:064x}", 1) {
        return Ok(true);
    }
    ensure!(
        val == format!("0x{:064x}", 0),
        "{check} must return one ABI bool. Check the configured contract and function."
    );
    Ok(false)
}
