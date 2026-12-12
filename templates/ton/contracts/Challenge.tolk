struct State {
    player: address
    solved: bool
}

fun onInternalMessage(in: InMessage) {
    if (in.body.isEmpty()) {
        return;
    }
    var state = State.fromCell(contract.getData());
    assert (in.senderAddress == state.player) throw 100;
    assert (in.body.loadUint(32) == 1) throw 101;
    state.solved = true;
    contract.setData(state.toCell());
}

get fun is_solved(): bool {
    return State.fromCell(contract.getData()).solved;
}
