use near_sdk::{AccountId, PanicOnDefault, env, near, require};

#[near(contract_state)]
#[derive(PanicOnDefault)]
pub struct Challenge {
    player: AccountId,
    complete: bool,
}

#[near]
impl Challenge {
    #[init]
    pub fn new(player: AccountId) -> Self {
        Self {
            player,
            complete: false,
        }
    }

    pub fn finish(&mut self) {
        require!(env::predecessor_account_id() == self.player, "Wrong player");
        self.complete = true;
    }

    pub fn is_solved(&self) -> bool {
        self.complete
    }
}
