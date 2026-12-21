# Benchmarks for cchecksum

This directory contains a focused CodSpeed benchmark suite for `cchecksum`.

## Benchmark Files

- `test_checksum_benchmarks.py`: Measures `to_checksum_address` throughput across string, bytes, and bytearray inputs.

Every case runs twice, because `to_checksum_address` remembers the hash of addresses it has seen and the benchmarks repeat the same few addresses:

- `test_to_checksum_address` and `test_to_checksum_address_multi` run with that cache off. They measure an address seen for the first time.
- `test_to_checksum_address_repeated` and `test_to_checksum_address_multi_repeated` run with it on. They measure an address seen before.

## Running Benchmarks

Install dependencies:

```
pip install . -r requirements-codspeed.txt
```

Run CodSpeed locally:

```
pytest --codspeed benchmarks/
```
