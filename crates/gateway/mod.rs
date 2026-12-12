use crate::adapters::Node;
use anyhow::{Result, ensure};
use serde_json::{Value, json};
const EVM: &[&str] = &[
    "eth_chainId",
    "web3_clientVersion",
    "net_version",
    "eth_blockNumber",
    "eth_gasPrice",
    "eth_maxPriorityFeePerGas",
    "eth_feeHistory",
    "eth_getTransactionCount",
    "eth_estimateGas",
    "eth_getBalance",
    "eth_getBlockByNumber",
    "eth_getBlockByHash",
    "eth_getCode",
    "eth_getLogs",
    "eth_getStorageAt",
    "eth_getTransactionByHash",
    "eth_getTransactionReceipt",
    "eth_call",
    "eth_sendRawTransaction",
];
fn allowed(chain: &str, method: &str) -> bool {
    match chain {
        "evm" => EVM.contains(&method),
        "polkadot" => matches!(
            method,
            "system_health"
                | "system_chain"
                | "system_name"
                | "system_properties"
                | "state_getRuntimeVersion"
                | "state_getMetadata"
                | "state_getStorage"
                | "chain_getHeader"
                | "chain_getBlockHash"
                | "chain_getFinalizedHead"
                | "chain_getBlock"
                | "system_accountNextIndex"
                | "author_submitExtrinsic"
                | "rpc_methods"
        ),
        "cosmos" => matches!(
            method,
            "status"
                | "abci_query"
                | "block"
                | "block_results"
                | "tx"
                | "broadcast_tx_sync"
                | "broadcast_tx_async"
                | "health"
        ),
        "sui" => matches!(
            method,
            "rpc.discover"
                | "sui_getChainIdentifier"
                | "sui_getObject"
                | "sui_getNormalizedMoveFunction"
                | "suix_getBalance"
                | "suix_getCoins"
                | "suix_getReferenceGasPrice"
                | "sui_getTransactionBlock"
                | "sui_executeTransactionBlock"
                | "sui_dryRunTransactionBlock"
                | "suix_getOwnedObjects"
                | "sui_getLatestCheckpointSequenceNumber"
                | "sui_multiGetObjects"
                | "sui_getProtocolConfig"
        ),
        "near" => matches!(
            method,
            "status"
                | "query"
                | "block"
                | "broadcast_tx_commit"
                | "broadcast_tx_async"
                | "send_tx"
                | "tx"
                | "gas_price"
                | "health"
        ),
        "bitcoin" => matches!(
            method,
            "getblockcount"
                | "getblockhash"
                | "getblockchaininfo"
                | "getrawtransaction"
                | "gettxout"
                | "sendrawtransaction"
                | "estimatesmartfee"
                | "getnetworkinfo"
                | "getblock"
                | "getrawmempool"
        ),
        "solana" => matches!(
            method,
            "getBalance"
                | "getVersion"
                | "getAccountInfo"
                | "getMultipleAccounts"
                | "getTransaction"
                | "getBlockHeight"
                | "getLatestBlockhash"
                | "getFeeForMessage"
                | "getSignatureStatuses"
                | "getSlot"
                | "getHealth"
                | "getGenesisHash"
                | "sendTransaction"
                | "simulateTransaction"
                | "getMinimumBalanceForRentExemption"
        ),
        "starknet" => matches!(
            method,
            "starknet_chainId"
                | "starknet_blockNumber"
                | "starknet_getTransactionReceipt"
                | "starknet_getNonce"
                | "starknet_call"
                | "starknet_getClassAt"
                | "starknet_getClassHashAt"
                | "starknet_getTransactionStatus"
                | "starknet_estimateFee"
                | "starknet_addInvokeTransaction"
                | "starknet_getBlockWithTxHashes"
                | "starknet_specVersion"
        ),
        "ton" => matches!(
            method,
            "sendBoc"
                | "getAddressBalance"
                | "getMasterchainInfo"
                | "getAddressInformation"
                | "runGetMethod"
        ),
        _ => false,
    }
}
fn validate(chain: &str, request: &Value) -> bool {
    request.is_object()
        && request["jsonrpc"] == "2.0"
        && request["method"]
            .as_str()
            .is_some_and(|m| allowed(chain, m))
        && matches!(
            request["params"],
            Value::Null | Value::Object(_) | Value::Array(_)
        )
        && (request["id"].is_number() || request["id"].is_string() || request["id"].is_null())
}
pub async fn rpc(n: &Node, v: Value) -> Result<Value> {
    let requests = v
        .as_array()
        .map(Vec::as_slice)
        .unwrap_or_else(|| std::slice::from_ref(&v));
    ensure!((1..=16).contains(&requests.len()), "Invalid batch");
    if !requests.iter().all(|r| validate(&n.chain, r)) {
        return Ok(
            json!({"jsonrpc":"2.0","error":{"code":-32601,"message":"Method unavailable"},"id":v.get("id")}),
        );
    }
    let mut response = n.forward(&v).await?;
    if requests
        .iter()
        .any(|r| matches!(r["method"].as_str(), Some("rpc_methods" | "rpc.discover")))
    {
        filter_discovery(&n.chain, &mut response);
    }
    Ok(response)
}

// Native clients use this list to choose between equivalent RPC calls.
fn filter_discovery(chain: &str, response: &mut Value) {
    if let Some(batch) = response.as_array_mut() {
        batch
            .iter_mut()
            .for_each(|item| filter_discovery(chain, item));
    } else if let Some(methods) = response
        .pointer_mut("/result/methods")
        .and_then(Value::as_array_mut)
    {
        methods.retain(|m| {
            m.as_str()
                .or_else(|| m["name"].as_str())
                .is_some_and(|name| allowed(chain, name))
        });
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn discovery_only_advertises_supported_operations() {
        let mut batch = json!([
            {"id":2, "result":{"methods":["chain_getBlockHash", "unlisted", "system_accountNextIndex"]}},
            {"id":1, "result":"unchanged"}
        ]);
        filter_discovery("polkadot", &mut batch);
        let mut discover =
            json!({"result":{"methods":[{"name":"unlisted"},{"name":"suix_getCoins"}]}});
        filter_discovery("sui", &mut discover);
        assert_eq!(
            discover["result"]["methods"],
            json!([{"name":"suix_getCoins"}])
        );
        assert_eq!(
            batch[0]["result"]["methods"],
            json!(["chain_getBlockHash", "system_accountNextIndex"])
        );
        assert_eq!(batch[1]["result"], "unchanged");
    }
    #[test]
    fn closed_by_default() {
        assert!(!allowed("unknown", "eth_chainId"));
        assert!(!allowed("evm", "unlisted"));
        assert!(allowed("evm", "eth_sendRawTransaction"));
        assert!(!validate("evm", &json!({})));
        assert!(allowed("ton", "runGetMethod"));
        assert!(!allowed("ton", "chainpit_deploy"));
        assert!(!allowed("ton", "chainpit_seal"));
        assert!(!allowed("sui", "unsafe_publish"));
    }
}
