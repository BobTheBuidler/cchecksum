import os
import subprocess
import sys
import time
from binascii import unhexlify
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import eth_utils
import pytest

import cchecksum
from cchecksum import to_checksum_address, to_checksum_address_many

benchmark_addresses = []
range_start = 100000000000000000000000000000000000000000


@lru_cache(maxsize=None)
def __get_prefix(addrlen: int) -> str:
    return f"0x{'0' * (40 - len(address))}"


for i in range(range_start, range_start + 500000):
    address = hex(i)[2:]
    address = f"{__get_prefix(len(address))}{address}"
    benchmark_addresses.append(address)


def test_checksum_str_lower() -> None:
    lower = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2".lower()
    assert to_checksum_address(lower) == "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"


def test_checksum_str_upper() -> None:
    lower = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2".upper()
    assert to_checksum_address(lower) == "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"


def test_checksum_str_mixed() -> None:
    lower = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
    assert to_checksum_address(lower) == "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"


def test_checksum_str_no_0x_prefix_lower() -> None:
    lower = "C02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2".lower()
    assert to_checksum_address(lower) == "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"


def test_checksum_str_no_0x_prefix_upper() -> None:
    lower = "C02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2".upper()
    assert to_checksum_address(lower) == "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"


def test_checksum_str_no_0x_prefix_mixed() -> None:
    lower = "C02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
    assert to_checksum_address(lower) == "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"


def test_checksum_bytes() -> None:
    bytes = unhexlify("C02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2")
    assert to_checksum_address(bytes) == "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"


def test_checksum_many_str() -> None:
    addresses = benchmark_addresses[:10]
    expected = [to_checksum_address(addr) for addr in addresses]
    assert to_checksum_address_many(addresses) == expected


def test_checksum_many_bytes() -> None:
    addresses = benchmark_addresses[:10]
    addresses_bytes = [unhexlify(addr[2:]) for addr in addresses]
    expected = [to_checksum_address(addr) for addr in addresses_bytes]
    assert to_checksum_address_many(addresses_bytes) == expected


def test_checksum_many_packed_bytes() -> None:
    addresses = benchmark_addresses[:5]
    packed = b"".join(unhexlify(addr[2:]) for addr in addresses)
    expected = [to_checksum_address(addr) for addr in addresses]
    assert to_checksum_address_many(packed) == expected


def test_checksum_many_packed_memoryview() -> None:
    addresses = benchmark_addresses[:5]
    packed = b"".join(unhexlify(addr[2:]) for addr in addresses)
    expected = [to_checksum_address(addr) for addr in addresses]
    assert to_checksum_address_many(memoryview(packed)) == expected


def test_checksum_many_packed_length_error() -> None:
    with pytest.raises(ValueError, match="multiple of 20"):
        to_checksum_address_many(b"\x00" * 21)


def test_checksum_many_invalid_item_type() -> None:
    with pytest.raises(TypeError, match="Unsupported type"):
        to_checksum_address_many([1])


def test_type_error() -> None:
    input = object()
    try:
        eth_utils.to_checksum_address(input)
    except TypeError as e:
        with pytest.raises(TypeError, match=str(e)):
            to_checksum_address(input)
    else:
        raise RuntimeError("this should not happen")


def test_int_type_error() -> None:
    # this gives a ValueError in eth_utils but that's weird
    with pytest.raises(
        TypeError,
        match="Unsupported type: '<class 'int'>'. Must be one of: bool, str, bytes, bytearray or int.",
    ):
        to_checksum_address(0)


def test_none_type_error() -> None:
    # this gives a ValueError in eth_utils but that's due to an implementation detail of hexstr_to_str
    with pytest.raises(
        TypeError,
        match="Unsupported type: '<class 'NoneType'>'. Must be one of: bool, str, bytes, bytearray or int.",
    ):
        to_checksum_address(None)


def test_value_error() -> None:
    input = "i am a bad string"
    try:
        eth_utils.to_checksum_address(input)
    except ValueError as e:
        with pytest.raises(ValueError, match=str(e)):
            to_checksum_address(input)
    else:
        raise RuntimeError("this should not happen")


def test_value_error_reports_original_string() -> None:
    # Hex characters ahead of the invalid one must not come back lowercased in the message.
    value = "0xABCDEFG"
    try:
        eth_utils.to_checksum_address(value)
    except ValueError as e:
        with pytest.raises(ValueError, match=str(e)):
            to_checksum_address(value)
        with pytest.raises(ValueError, match=str(e)):
            to_checksum_address_many([value])
    else:
        raise RuntimeError("this should not happen")


@pytest.mark.parametrize("char", ["A", "B", "C", "D", "E", "F"])
def test_single_char_str_does_not_mutate_shared_bytes(char: str) -> None:
    # CPython keeps one shared bytes object per single-byte value, and encoding a
    # one-character str returns it. Normalizing the address must not lowercase it in place.
    code = ord(char)
    with pytest.raises(ValueError, match="Unknown format"):
        to_checksum_address(char)
    with pytest.raises(ValueError, match="Unknown format"):
        to_checksum_address_many([char])
    assert char.encode("ascii")[0] == code
    assert bytes([code])[0] == code


def test_str_inputs_under_debug_allocator(tmp_path) -> None:
    # The debug allocator overwrites memory as soon as it is freed, so reading a freed
    # buffer while normalizing a str shows up as a wrong result or an exception.
    expected = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
    values = [
        expected,
        expected.lower(),
        expected.upper().replace("0X", "0x"),
        expected.upper(),
        expected[2:],
        expected[2:].lower(),
        expected[2:].upper(),
    ]
    package_parent = os.path.dirname(os.path.dirname(os.path.abspath(cchecksum.__file__)))
    script = "\n".join(
        [
            "import sys",
            f"sys.path.insert(0, {package_parent!r})",
            "from cchecksum import to_checksum_address, to_checksum_address_many",
            f"expected = {expected!r}",
            f"values = {values!r}",
            "for value in values:",
            "    assert to_checksum_address(value) == expected, value",
            "assert to_checksum_address_many(values) == [expected] * len(values)",
        ]
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        env={**os.environ, "PYTHONMALLOC": "debug"},
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr


def test_benchmark() -> None:
    start = time.time()
    checksummed = list(map(to_checksum_address, benchmark_addresses))
    cython_duration = time.time() - start
    print(f"cython took {cython_duration}s")
    start = time.time()
    python = list(map(eth_utils.to_checksum_address, benchmark_addresses))
    python_duration = time.time() - start
    print(f"python took {python_duration}s")
    assert checksummed == python
    assert cython_duration < python_duration
    print(f"took {cython_duration/python_duration}% of the time")


def test_threadsafety() -> None:
    test_addresses = benchmark_addresses[:1000]
    executor = ThreadPoolExecutor(100)
    fast_way = executor.map(to_checksum_address, test_addresses)
    slow_way = executor.map(eth_utils.to_checksum_address, test_addresses)
    assert list(fast_way) == list(slow_way)
