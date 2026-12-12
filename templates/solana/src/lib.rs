#![no_std]

use pinocchio::{
    account_info::AccountInfo, no_allocator, program_entrypoint, program_error::ProgramError,
    pubkey::Pubkey, ProgramResult,
};

program_entrypoint!(process_instruction);
no_allocator!();
#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    unsafe { pinocchio::syscalls::abort() }
}

fn process_instruction(program: &Pubkey, accounts: &[AccountInfo], data: &[u8]) -> ProgramResult {
    let [state, player] = accounts else {
        return Err(ProgramError::NotEnoughAccountKeys);
    };
    if !state.is_owned_by(program) || !state.is_writable() || state.data_len() != 33 {
        return Err(ProgramError::InvalidAccountData);
    }
    let mut stored = state.try_borrow_mut_data()?;
    match data {
        [0] if state.is_signer() && stored.iter().all(|b| *b == 0) => {
            stored[..32].copy_from_slice(player.key());
        }
        [1] if player.is_signer() && &stored[..32] == player.key() => {
            stored[32] = 1;
        }
        _ => return Err(ProgramError::InvalidInstructionData),
    }
    Ok(())
}
