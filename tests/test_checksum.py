import os
import random
import subprocess
import sys
import sysconfig
import threading
import time
from binascii import unhexlify
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import eth_utils
import pytest

import cchecksum
from cchecksum import to_checksum_address, to_checksum_address_many
from cchecksum._checksum import _cache_enabled, _cache_slot, _set_cache_enabled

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


ADDRESS = "0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2"
ADDRESS_BYTES = unhexlify(ADDRESS[2:])


class StrSubclass(str):
    pass


class BytesSubclass(bytes):
    pass


class BytearraySubclass(bytearray):
    pass


# Well-formed str, bytes and bytearray inputs are read directly from the object passed in.
# Subclass instances and every input that has to raise go through the general code instead.
# These tests cover both routes and the line between them.
EVERY_INPUT_FORM = {
    "str lower 0x": ADDRESS.lower(),
    "str upper 0x": "0x" + ADDRESS[2:].upper(),
    "str mixed 0x": ADDRESS,
    "str lower 0X": "0X" + ADDRESS[2:].lower(),
    "str upper 0X": ADDRESS.upper(),
    "str mixed 0X": "0X" + ADDRESS[2:],
    "str lower no prefix": ADDRESS[2:].lower(),
    "str upper no prefix": ADDRESS[2:].upper(),
    "str mixed no prefix": ADDRESS[2:],
    "bytes": ADDRESS_BYTES,
    "bytearray": bytearray(ADDRESS_BYTES),
    "str subclass": StrSubclass(ADDRESS.lower()),
    "str subclass no prefix": StrSubclass(ADDRESS[2:].upper()),
    "bytes subclass": BytesSubclass(ADDRESS_BYTES),
    "bytearray subclass": BytearraySubclass(ADDRESS_BYTES),
}


@pytest.mark.parametrize("value", EVERY_INPUT_FORM.values(), ids=EVERY_INPUT_FORM.keys())
def test_checksum_every_input_form(value) -> None:
    result = to_checksum_address(value)
    assert result == ADDRESS
    assert type(result) is str


def test_checksum_matches_eth_utils_for_every_input_type() -> None:
    rng = random.Random(55)
    for _ in range(2000):
        raw = bytes(rng.getrandbits(8) for _ in range(20))
        expected = eth_utils.to_checksum_address(raw)
        assert to_checksum_address(raw) == expected
        assert to_checksum_address(bytearray(raw)) == expected
        assert to_checksum_address(raw.hex()) == expected
        assert to_checksum_address("0x" + raw.hex().upper()) == expected
        assert to_checksum_address(expected) == expected


@pytest.mark.parametrize("length", [0, 1, 19, 21, 32, 40])
@pytest.mark.parametrize("kind", [bytes, bytearray, BytesSubclass, BytearraySubclass])
def test_checksum_bytes_of_the_wrong_length(kind, length: int) -> None:
    with pytest.raises(ValueError, match="Unknown format"):
        to_checksum_address(kind(b"\x11" * length))


@pytest.mark.parametrize("prefix", ["", "0x", "0X"])
@pytest.mark.parametrize("length", [0, 1, 38, 39, 41, 42, 43])
def test_checksum_str_of_the_wrong_length(prefix: str, length: int) -> None:
    with pytest.raises(ValueError, match="Unknown format"):
        to_checksum_address(prefix + "a" * length)


@pytest.mark.parametrize("prefix", ["", "0x", "0X"])
@pytest.mark.parametrize("position", [0, 20, 39])
@pytest.mark.parametrize("char", ["g", "G", "x", " ", "\x00", "/", ":", "@", "`", "\x7f"])
def test_checksum_str_with_one_invalid_character(prefix: str, position: int, char: str) -> None:
    digits = ["a"] * 40
    digits[position] = char
    with pytest.raises(ValueError, match="when sending a str, it must be a hex string"):
        to_checksum_address(prefix + "".join(digits))


@pytest.mark.parametrize("char", ["\xe9", "\u0100", "\U0001f600"])
@pytest.mark.parametrize("prefix", ["", "0x"])
def test_checksum_str_that_is_not_ascii(prefix: str, char: str) -> None:
    for value in (prefix + char * 40, prefix + "a" * 39 + char, prefix + char + "a" * 39):
        with pytest.raises(ValueError):
            to_checksum_address(value)


def test_checksum_leaves_its_input_alone() -> None:
    as_str = "0X" + ADDRESS[2:].upper()
    as_bytes = bytes(ADDRESS_BYTES)
    as_bytearray = bytearray(ADDRESS_BYTES)
    for value in (as_str, as_bytes, as_bytearray):
        copy = type(value)(value)
        references = sys.getrefcount(value)
        results = [to_checksum_address(value) for _ in range(100)]
        assert value == copy
        assert sys.getrefcount(value) == references
        assert results == [ADDRESS] * 100
        # every call builds its own str
        assert len({id(result) for result in results}) == 100

    # the result does not follow later changes to a bytearray
    result = to_checksum_address(as_bytearray)
    as_bytearray[:] = b"\x00" * 20
    assert result == ADDRESS
    assert to_checksum_address(as_bytearray) == "0x" + "0" * 40


def test_checksum_bytearray_resized_by_another_thread() -> None:
    # The first 20 bytes never change, so whenever the bytearray is 20 bytes long the answer
    # is the same. Reading it while another thread moves its memory must not go wrong.
    shared = bytearray(ADDRESS_BYTES)
    stop = threading.Event()

    def resize() -> None:
        while not stop.is_set():
            try:
                shared.extend(bytes(4096))
                del shared[20:]
            except BufferError:
                pass  # it was being read at that moment

    thread = threading.Thread(target=resize)
    thread.start()
    deadline = time.monotonic() + 2
    try:
        for _ in range(20000):
            if time.monotonic() > deadline:
                break
            try:
                result = to_checksum_address(shared)
            except ValueError:
                continue  # it was longer than 20 bytes at that moment
            assert result == ADDRESS
    finally:
        stop.set()
        thread.join()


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


LIST_RACE_SCRIPT = """
import sys
import threading
import time

sys.path.insert(0, PACKAGE_PARENT)
from cchecksum import to_checksum_address, to_checksum_address_many

kind = sys.argv[1]
raw = [bytes([i % 256, i // 256]) + bytes(18) for i in range(2000)]
expected = {to_checksum_address(item) for item in raw}
deadline = time.monotonic() + 2
problems = []


def fresh(item):
    # A new object every time, so the one it replaces is freed.
    return bytes(bytearray(item)) if kind == "bytes" else "0x" + item.hex()


shared = [fresh(item) for item in raw]


def checksum() -> None:
    while time.monotonic() < deadline and not problems:
        try:
            results = to_checksum_address_many(shared)
        except BaseException as e:
            problems.append(repr(e))
            return
        if not expected.issuperset(results):
            problems.append("wrong result")


def change() -> None:
    size = 500
    while time.monotonic() < deadline and not problems:
        shared[:] = [fresh(item) for item in raw[:size]]
        size = 500 + (size + 37) % 1500


threads = [threading.Thread(target=checksum) for _ in range(3)]
threads.append(threading.Thread(target=change))
for thread in threads:
    thread.start()
for thread in threads:
    thread.join()
sys.exit("; ".join(problems) if problems else 0)
"""


@pytest.mark.parametrize("kind", ["bytes", "str"])
def test_checksum_many_list_changed_by_another_thread(kind: str, tmp_path) -> None:
    # Other threads can run while a list is being checksummed. One that replaces the items
    # and changes the length must not make the call read freed items or past the end.
    # This runs in its own process so that a crash is a failed test and not a dead test run.
    package_parent = os.path.dirname(os.path.dirname(os.path.abspath(cchecksum.__file__)))
    script = LIST_RACE_SCRIPT.replace("PACKAGE_PARENT", repr(package_parent))
    command = [sys.executable]
    if sysconfig.get_config_var("Py_GIL_DISABLED"):
        # A free-threaded build may still switch the GIL on at import, which would hide this.
        command += ["-X", "gil=0"]
    result = subprocess.run(
        [*command, "-c", script, kind],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr or f"exit code {result.returncode}"


@pytest.mark.skipif(
    not sysconfig.get_config_var("Py_GIL_DISABLED"), reason="needs a free-threaded build"
)
def test_import_leaves_the_gil_off(tmp_path) -> None:
    # On a free-threaded build, importing a module that has not declared itself safe without
    # the GIL switches the GIL back on for the whole process. This runs in its own process
    # because other packages imported by this test run may have switched it on already.
    package_parent = os.path.dirname(os.path.dirname(os.path.abspath(cchecksum.__file__)))
    script = "\n".join(
        [
            "import sys",
            f"sys.path.insert(0, {package_parent!r})",
            "import cchecksum",
            "assert not sys._is_gil_enabled(), 'importing cchecksum switched the GIL on'",
        ]
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        env={key: value for key, value in os.environ.items() if key != "PYTHON_GIL"},
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr


def _addresses_in_one_cache_slot(count: int, same_tag: bool) -> list:
    """
    Find ``count`` addresses that to_checksum_address keeps in the same cache slot, so that
    each one pushes the others out of it.

    With ``same_tag`` their one-byte tags match as well, which leaves it to the comparison of
    the whole address to tell them apart. Without it every tag is different.
    """
    rng = random.Random(55)
    found = {}
    while True:
        address = "0x" + rng.randbytes(20).hex()
        slot, tag = _cache_slot(address[2:].encode())
        if same_tag:
            group = found.setdefault((slot, tag), {})
            group[address] = address
        else:
            group = found.setdefault(slot, {})
            group.setdefault(tag, address)
        if len(group) == count:
            return list(group.values())


@pytest.mark.parametrize("same_tag", [False, True], ids=["different tags", "same tag"])
def test_checksum_addresses_that_share_a_cache_slot(same_tag: bool) -> None:
    # The cache has one place for each address, and these three have the same place. Whichever
    # was checksummed last is the one remembered, and none may ever get another's result.
    addresses = _addresses_in_one_cache_slot(3, same_tag)
    assert len({_cache_slot(address[2:].encode())[0] for address in addresses}) == 1
    expected = [eth_utils.to_checksum_address(address) for address in addresses]
    for _ in range(3):
        # In turn: every call finds another address in the slot and replaces it.
        for address, result in zip(addresses, expected):
            assert to_checksum_address(address) == result
        # Back to back: the calls after the first find their own address in the slot.
        for address, result in zip(addresses, expected):
            assert to_checksum_address(address) == result
            assert to_checksum_address(bytes.fromhex(address[2:])) == result
            assert to_checksum_address(result) == result


def test_checksum_repeated_addresses_match_eth_utils() -> None:
    # The first call for an address computes its hash and the later ones reuse it, whatever
    # form the address arrives in.
    rng = random.Random(77)
    for _ in range(500):
        raw = rng.randbytes(20)
        expected = eth_utils.to_checksum_address(raw)
        forms = (
            raw,
            bytearray(raw),
            raw.hex(),
            "0x" + raw.hex(),
            "0X" + raw.hex().upper(),
            expected,
        )
        for _ in range(3):
            for value in forms:
                assert to_checksum_address(value) == expected


def test_checksum_more_addresses_than_the_cache_holds() -> None:
    # Far more addresses than the cache has room for, twice over, so remembered addresses are
    # replaced all the time. to_checksum_address_many does not use the cache, which makes it
    # an independent check here.
    rng = random.Random(99)
    addresses = ["0x" + rng.randbytes(20).hex() for _ in range(200_000)]
    expected = to_checksum_address_many(addresses)
    for _ in range(2):
        assert [to_checksum_address(address) for address in addresses] == expected


CACHE_SWITCH_SCRIPT = """
import random
import sys

sys.path.insert(0, PACKAGE_PARENT)
from cchecksum import to_checksum_address, to_checksum_address_many
from cchecksum._checksum import _cache_enabled

if _cache_enabled() is not (sys.argv[1] == "on"):
    sys.exit(f"the cache is {'on' if _cache_enabled() else 'off'}")
rng = random.Random(7)
raw = [rng.randbytes(20) for _ in range(2000)]
expected = to_checksum_address_many(raw)
for _ in range(3):
    for item, result in zip(raw, expected):
        for value in (item, "0x" + item.hex(), item.hex().upper(), result):
            if to_checksum_address(value) != result:
                sys.exit(f"wrong result for {value!r}")
"""


@pytest.mark.parametrize(
    "setting, state",
    [(None, "on"), ("1", "on"), ("0", "off"), ("false", "off"), (" OFF ", "off"), ("no", "off")],
)
def test_cache_switch(setting, state: str, tmp_path) -> None:
    # CCHECKSUM_CACHE is read once, when cchecksum is imported, so each setting needs a
    # process of its own. Results must be right with the cache off as well as on.
    package_parent = os.path.dirname(os.path.dirname(os.path.abspath(cchecksum.__file__)))
    script = CACHE_SWITCH_SCRIPT.replace("PACKAGE_PARENT", repr(package_parent))
    env = {key: value for key, value in os.environ.items() if key != "CCHECKSUM_CACHE"}
    if setting is not None:
        env["CCHECKSUM_CACHE"] = setting
    result = subprocess.run(
        [sys.executable, "-c", script, state],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr or f"exit code {result.returncode}"


def test_cache_switched_while_running() -> None:
    # The benchmarks turn the cache off and on inside one process. Results must stay right
    # across every change, including for addresses stored before it was turned off.
    was_enabled = _cache_enabled()
    rng = random.Random(91)
    addresses = ["0x" + rng.randbytes(20).hex() for _ in range(200)]
    expected = [eth_utils.to_checksum_address(address) for address in addresses]
    try:
        for enabled in (True, False, True, False, True):
            _set_cache_enabled(enabled)
            assert _cache_enabled() is enabled
            for _ in range(2):
                assert [to_checksum_address(address) for address in addresses] == expected
    finally:
        _set_cache_enabled(was_enabled)
    assert _cache_enabled() is was_enabled


CACHE_RACE_SCRIPT = """
import random
import sys
import threading
import time

sys.path.insert(0, PACKAGE_PARENT)
from cchecksum import to_checksum_address, to_checksum_address_many
from cchecksum._checksum import _cache_enabled, _cache_slot

assert _cache_enabled() and not sys._is_gil_enabled()

# Three addresses that the cache keeps in one slot under one tag. Every call that does not
# find its own address there overwrites the slot while other threads are reading it.
rng = random.Random(55)
found = {}
while True:
    address = "0x" + rng.randbytes(20).hex()
    group = found.setdefault(_cache_slot(address[2:].encode()), [])
    group.append(address)
    if len(group) == 3:
        break
expected = to_checksum_address_many(group)  # does not use the cache
deadline = time.monotonic() + 2
problems = []


def checksum(seed: int) -> None:
    calls = list(zip(group, expected)) * 200
    random.Random(seed).shuffle(calls)
    while time.monotonic() < deadline and not problems:
        for address, result in calls:
            if to_checksum_address(address) != result:
                problems.append(f"wrong result for {address}")
                return


threads = [threading.Thread(target=checksum, args=(seed,)) for seed in range(4)]
for thread in threads:
    thread.start()
for thread in threads:
    thread.join()
sys.exit("; ".join(problems) if problems else 0)
"""


@pytest.mark.skipif(
    not sysconfig.get_config_var("Py_GIL_DISABLED"), reason="needs a free-threaded build"
)
def test_cache_slot_shared_by_threads(tmp_path) -> None:
    # Without the GIL several threads can read and overwrite one cache slot at the same
    # moment. A reader must never pair one address with the hash of another.
    # A regular build skips this: there the GIL lets only one thread into the cache at a time.
    package_parent = os.path.dirname(os.path.dirname(os.path.abspath(cchecksum.__file__)))
    script = CACHE_RACE_SCRIPT.replace("PACKAGE_PARENT", repr(package_parent))
    result = subprocess.run(
        [sys.executable, "-X", "gil=0", "-c", script],
        cwd=tmp_path,
        env={key: value for key, value in os.environ.items() if key != "CCHECKSUM_CACHE"},
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr or f"exit code {result.returncode}"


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
        unhexlify(expected[2:]),
        bytearray(unhexlify(expected[2:])),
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
