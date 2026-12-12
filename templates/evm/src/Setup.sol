// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;
import {Challenge} from "./Challenge.sol";

contract Setup is Challenge {
    // Optional funding example in deploy.py. Deposits stay in this contract.
    // function deposit() external payable {}

    function isSolved() external view returns (bool) {
        return complete;
    }
}
