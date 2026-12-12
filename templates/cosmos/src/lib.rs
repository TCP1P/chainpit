use cosmwasm_std::{
    Binary, Deps, DepsMut, Env, MessageInfo, Response, StdError, StdResult, entry_point,
    to_json_binary,
};
use serde::Deserialize;

#[derive(Deserialize)]
pub struct Init {
    player: String,
}

#[derive(Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Execute {
    Finish {},
}

#[derive(Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Query {
    IsSolved {},
}

#[entry_point]
pub fn instantiate(deps: DepsMut, _: Env, _: MessageInfo, msg: Init) -> StdResult<Response> {
    let player = deps.api.addr_validate(&msg.player)?;
    deps.storage.set(b"player", player.as_bytes());
    Ok(Response::new())
}

#[entry_point]
pub fn execute(deps: DepsMut, _: Env, info: MessageInfo, _: Execute) -> StdResult<Response> {
    if deps.storage.get(b"player").as_deref() != Some(info.sender.as_bytes()) {
        return Err(StdError::generic_err("Wrong player"));
    }
    deps.storage.set(b"complete", b"1");
    Ok(Response::new())
}

#[entry_point]
pub fn query(deps: Deps, _: Env, _: Query) -> StdResult<Binary> {
    to_json_binary(&deps.storage.get(b"complete").is_some())
}
