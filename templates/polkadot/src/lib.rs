#![no_std]

use pallet_contracts_uapi::{HostFn, HostFnImpl as Host};

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    core::arch::wasm32::unreachable()
}

#[unsafe(no_mangle)]
pub extern "C" fn deploy() {
    let mut player = [0; 32];
    Host::input(&mut player.as_mut_slice());
    Host::set_storage_v2(b"player", &player);
    Host::set_storage_v2(b"solved", &[0]);
}

#[unsafe(no_mangle)]
pub extern "C" fn call() {
    let mut player = [0; 32];
    Host::get_storage_v1(b"player", &mut player.as_mut_slice()).unwrap();
    let mut sender = [0; 32];
    Host::caller(&mut sender.as_mut_slice());
    let mut action = [0; 1];
    Host::input(&mut action.as_mut_slice());
    assert!(sender == player && action == [1]);
    Host::set_storage_v2(b"solved", &[1]);
}
