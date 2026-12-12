module challenge::practice;

public struct Challenge has key, store {
    id: UID,
    solved: bool,
}

fun init(ctx: &mut TxContext) {
    let challenge = Challenge { id: object::new(ctx), solved: false };
    transfer::transfer(challenge, ctx.sender());
}

public entry fun finish(challenge: &mut Challenge) {
    challenge.solved = true;
}
