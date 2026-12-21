from collections.abc import Iterator

import pytest
from pytest_codspeed import BenchmarkFixture

from benchmarks.data import CONTAINER_CASES, CONTAINER_CASE_IDS, SINGLE_CASES, SINGLE_CASE_IDS
from cchecksum import to_checksum_address
from cchecksum._checksum import _cache_enabled, _set_cache_enabled

# to_checksum_address remembers the hash of addresses it has seen, and every benchmark here
# feeds it the same few addresses over and over. Left alone, they would all measure a
# remembered address and none would measure the hash. So each case runs twice: with the
# cache off, which is the cost of an address seen for the first time, and with it on, which
# is the cost of an address seen before.


@pytest.fixture
def cache_off() -> Iterator[None]:
    was_enabled = _cache_enabled()
    _set_cache_enabled(False)
    yield
    _set_cache_enabled(was_enabled)


@pytest.fixture
def cache_on() -> Iterator[None]:
    was_enabled = _cache_enabled()
    _set_cache_enabled(True)
    yield
    _set_cache_enabled(was_enabled)


@pytest.mark.benchmark(group="to_checksum_address_str")
@pytest.mark.parametrize("value", SINGLE_CASES, ids=SINGLE_CASE_IDS)
def test_to_checksum_address(benchmark: BenchmarkFixture, cache_off: None, value: str) -> None:
    @benchmark
    def run_10k():
        for _ in range(10_000):
            to_checksum_address(value)


@pytest.mark.benchmark(group="to_checksum_address_bytes_container")
@pytest.mark.parametrize("values", CONTAINER_CASES, ids=CONTAINER_CASE_IDS)
def test_to_checksum_address_multi(
    benchmark: BenchmarkFixture, cache_off: None, values: list[bytes]
) -> None:
    @benchmark
    def run_container():
        for value in values:
            to_checksum_address(value)


@pytest.mark.benchmark(group="to_checksum_address_str_repeated")
@pytest.mark.parametrize("value", SINGLE_CASES, ids=SINGLE_CASE_IDS)
def test_to_checksum_address_repeated(
    benchmark: BenchmarkFixture, cache_on: None, value: str
) -> None:
    @benchmark
    def run_10k():
        for _ in range(10_000):
            to_checksum_address(value)


@pytest.mark.benchmark(group="to_checksum_address_bytes_container_repeated")
@pytest.mark.parametrize("values", CONTAINER_CASES, ids=CONTAINER_CASE_IDS)
def test_to_checksum_address_multi_repeated(
    benchmark: BenchmarkFixture, cache_on: None, values: list[bytes]
) -> None:
    @benchmark
    def run_container():
        for value in values:
            to_checksum_address(value)
