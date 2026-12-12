module challenge::practice {
    struct Completed has key {}

    public entry fun finish(player: &signer) {
        move_to(player, Completed {});
    }

    #[view]
    public fun is_solved(player: address): bool {
        exists<Completed>(player)
    }
}
