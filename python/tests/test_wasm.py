import pytest

from chainpit._wasm import contract_code

HEADER = b"\0asm\x01\0\0\0"
FUNCTIONS = b"\x06deploy\0\x06\x04call\0\x08"
GLOBALS = b"\x0a__data_end\x03\x01\x0b__heap_base\x03\x02"


def exports(count, entries):
    return b"\x07" + bytes([len(entries) + 1, count]) + entries


def test_contract_exports_preserve_other_sections():
    before = HEADER + b"\x00\x03\x02ab"
    after = b"\x00\x03\x02cd"
    original = before + exports(4, FUNCTIONS + GLOBALS) + after
    expected = before + exports(2, FUNCTIONS) + after
    assert contract_code(original) == expected
    assert contract_code(expected) == expected


@pytest.mark.parametrize(
    "invalid", [b"", HEADER, HEADER + b"\x07\x80", HEADER + exports(2, GLOBALS)]
)
def test_invalid_module(invalid):
    with pytest.raises(ValueError):
        contract_code(invalid)
