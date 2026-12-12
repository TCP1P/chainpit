#[starknet::contract]
mod Challenge {
    use starknet::storage::{StoragePointerReadAccess, StoragePointerWriteAccess};
    use starknet::{ContractAddress, get_caller_address};

    #[storage]
    struct Storage {
        player: ContractAddress,
        solved: bool,
    }

    #[constructor]
    fn constructor(ref self: ContractState, player: ContractAddress) {
        self.player.write(player);
    }

    #[external(v0)]
    fn finish(ref self: ContractState) {
        assert(get_caller_address() == self.player.read(), 'player only');
        self.solved.write(true);
    }

    #[external(v0)]
    fn is_solved(self: @ContractState) -> bool {
        self.solved.read()
    }
}
