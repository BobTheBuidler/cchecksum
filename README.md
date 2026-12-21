## CChecksum

[![PyPI](https://img.shields.io/pypi/v/cchecksum.svg?logo=Python&logoColor=white)](https://pypi.org/project/cchecksum/)
[![Monthly Downloads](https://img.shields.io/pypi/dm/cchecksum)](https://pypistats.org/packages/cchecksum)

CChecksum is a ~30-40x faster drop-in replacement for `eth_utils.to_checksum_address`, implemented in C.

It keeps the exact same API as the existing implementation, exceptions and all.

Just `pip install cchecksum`, drop it in, and run your script with a substantial speed improvement.

Supported Python versions: CPython `3.9` through `3.15`. For full distribution-by-version coverage, see [DISTRIBUTIONS.md](./DISTRIBUTIONS.md).

<img width="626" height="196" alt="image" src="https://github.com/user-attachments/assets/36ee3e14-51ea-4996-a9e4-66615641ddaa" />

### Repeated addresses

`to_checksum_address` remembers the hash of addresses it has seen recently. Checksumming one of them again skips the hash, which is most of the work.

- Only plain bytes are stored: no Python objects are kept alive.
- It takes at most about 4 MB per process, and only as much as has been filled.
- An address can be replaced by a newer one at any time. That costs a hash the next time it comes up and never changes a result.
- `to_checksum_address_many` does not use it.

To turn it off, set the environment variable `CCHECKSUM_CACHE=0` before cchecksum is imported.
