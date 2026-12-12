// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;
import {Challenge} from "./Challenge.sol";

contract Setup is Challenge {
    function isSolved() external view returns (bool) {
        return complete;
    }
}
