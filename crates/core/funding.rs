//! Convert author amounts once, before starting any simulator.
use super::{Account, Config};
use anyhow::{Context, Result, bail, ensure};
use std::collections::BTreeMap;

pub fn units(chain: &str, source: &str) -> Result<u128> {
    let mut parts = source.split_whitespace();
    let value = parts.next().context("missing amount")?;
    let unit = parts.next().unwrap_or("").to_ascii_lowercase();
    let scale = match (chain, unit.as_str()) {
        (_, "")
        | ("evm", "wei")
        | ("solana", "lamports" | "lamport")
        | ("starknet", "fri")
        | ("bitcoin", "sat" | "sats")
        | ("near", "yoctonear")
        | ("aptos", "octa" | "octas")
        | ("ton", "nanoton")
        | ("sui", "mist")
        | ("cosmos", "stake")
        | ("polkadot", "planck") => 0,
        ("evm", "gwei") | ("solana", "sol") | ("sui", "sui") | ("ton", "ton") => 9,
        ("evm", "ether" | "eth") | ("starknet", "strk") => 18,
        ("bitcoin", "btc") | ("aptos", "apt") => 8,
        ("near", "near") => 24,
        _ => bail!("unknown unit {unit} for {chain}"),
    };
    let (whole, frac) = value.split_once('.').unwrap_or((value, ""));
    ensure!(
        parts.next().is_none()
            && !whole.is_empty()
            && whole
                .bytes()
                .chain(frac.bytes())
                .all(|b| b.is_ascii_digit())
            && frac.len() <= scale,
        "invalid balance {source}"
    );
    Ok(format!("{whole}{frac}{}", "0".repeat(scale - frac.len())).parse()?)
}

impl Config {
    pub fn default_balances(chain: &str) -> Result<(&'static str, &'static str)> {
        Ok(match chain {
            "evm" => ("10 ether", "100 ether"),
            "solana" => ("10 SOL", "10 SOL"),
            "aptos" => ("1 APT", "1 APT"),
            "near" => ("10 NEAR", "10 NEAR"),
            "cosmos" => ("500000000 stake", "400000000 stake"),
            "polkadot" => ("1000000000000000000 planck", "1000000000000000000 planck"),
            "bitcoin" => ("1 BTC", ""),
            "ton" => ("10 TON", ""),
            "starknet" => ("1000 STRK", "1000 STRK"),
            "sui" => ("10 SUI", "100 SUI"),
            _ => bail!("unsupported chain {chain}"),
        })
    }

    pub fn resolve_accounts(&mut self, at: impl Fn(&str) -> String) -> Result<()> {
        let chain = self.chain.as_str();
        let (player, deployer) = Self::default_balances(chain)?;
        for (name, balance) in [("player", player), ("deployer", deployer)] {
            if !balance.is_empty() {
                self.accounts.entry(name.into()).or_insert_with(|| Account {
                    balance: balance.into(),
                });
            }
        }
        for (role, account) in &self.accounts {
            let key = format!("accounts.{role}.balance");
            ensure!(
                role.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_') && !role.is_empty(),
                "{} requires an alphanumeric account name or underscores",
                at(&key)
            );
            ensure!(
                !matches!(chain, "bitcoin" | "ton") || role == "player",
                "{}: {chain} supports a player allocation only",
                at(&key)
            );
            let value = units(chain, &account.balance).with_context(|| at(&key))?;
            if matches!(
                chain,
                "solana" | "aptos" | "sui" | "ton" | "bitcoin" | "cosmos"
            ) {
                ensure!(
                    value <= u64::MAX as u128,
                    "{} exceeds the {chain} amount range",
                    at(&key)
                );
            }
            if matches!(
                chain,
                "aptos" | "sui" | "bitcoin" | "ton" | "near" | "cosmos"
            ) {
                ensure!(value > 0, "{} must be positive for {chain}", at(&key));
            }
        }
        Ok(())
    }

    /// Use decimal strings so even yoctoNEAR stays lossless in JSON and Node.
    pub fn allocations(&self) -> Result<BTreeMap<String, String>> {
        self.accounts
            .iter()
            .map(|(name, account)| {
                Ok((
                    name.clone(),
                    units(&self.chain, &account.balance)?.to_string(),
                ))
            })
            .collect()
    }
}

#[test]
fn exact_chain_units() {
    assert_eq!(units("near", "0.000000000000000000000001 NEAR").unwrap(), 1);
    assert_eq!(units("solana", "3.25 SOL").unwrap(), 3_250_000_000);
    assert_eq!(units("bitcoin", "0.00000001 BTC").unwrap(), 1);
    assert!(units("aptos", "1.000000001 APT").is_err());
    assert!(units("sui", "1 SOL").is_err());
}
