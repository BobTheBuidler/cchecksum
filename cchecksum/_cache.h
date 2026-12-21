#ifndef CCHECKSUM_CACHE_H
#define CCHECKSUM_CACHE_H

/*
 * A table that remembers the Keccak hash of recently checksummed addresses, so that
 * checksumming the same address again can skip the hash, which is most of the work.
 *
 * What is stored
 *   Plain bytes only: per slot, the 40 lowercase hex characters of one address and the
 *   first 20 bytes of its hash (all that EIP-55 reads). No Python object is stored, so
 *   nothing is kept alive.
 *
 * How it works
 *   An address always maps to the same slot. A lookup compares all 40 characters with the
 *   ones in that slot and uses the stored hash only if every one matches. Otherwise the
 *   caller hashes the address and stores it, replacing whatever the slot held. A slot shared
 *   by two addresses therefore costs time and can never give a wrong result.
 *
 *   Each slot also has a one-byte tag in a separate, much smaller array. The tag is a second
 *   number made from the address, and it is looked at first: if it differs, the address is
 *   not in the slot and the slot is not read at all. This matters for addresses that are
 *   new, because the slots are spread over megabytes, and waiting for one that has dropped
 *   out of the processor's cache can take a large part of the time the hash takes. The tag
 *   is only a hint. A tag that matches by chance, or that has gone stale, leads to the full
 *   comparison, which decides.
 *
 * Memory
 *   65,536 slots of 64 bytes and as many one-byte tags: 4 MiB plus 64 KiB at most, per
 *   process. Both are static storage that starts as zeros, so the operating system only
 *   provides memory for the parts that have been written. With the table switched off
 *   nothing is ever written.
 *
 * Threads
 *   Regular builds: every function here must be called with the GIL held. The GIL is then
 *   the lock, and the table is read and written as ordinary memory. (The extension cannot
 *   be loaded into more than one interpreter, so there is exactly one GIL.)
 *
 *   Free-threaded builds: several threads can be in the table at once, so each slot carries
 *   a version counter (a "seqlock"). A writer makes the counter odd, writes, then makes it
 *   even again. A reader takes the counter, copies the slot, and takes the counter again; if
 *   it was odd or has changed, the copy may be half-written and is thrown away as a miss.
 *   Nobody ever waits: a reader that loses falls back to hashing, and a writer that finds
 *   the slot busy does not store. The memory orders follow the usual seqlock recipe
 *   (H. Boehm, "Can seqlocks get along with programming language memory models?", 2012;
 *   the same shape as CPython's own _PySeqLock). Tags are read and written atomically but
 *   are not covered by the counter: being hints, they may disagree with their slot for a
 *   moment, and the worst that follows is one extra hash.
 *
 * This header defines the table itself, so it must be included by one C file only.
 * It expects Python.h to have been included already.
 */

#include <stdint.h>
#include <string.h>

#include "_keccak.h"

#define CCHECKSUM_CACHE_BITS 16
#define CCHECKSUM_CACHE_SLOTS (1u << CCHECKSUM_CACHE_BITS)

#if defined(_MSC_VER)
#  define CCHECKSUM_CACHE_ALIGNED __declspec(align(64))
#elif defined(__GNUC__)
#  define CCHECKSUM_CACHE_ALIGNED __attribute__((aligned(64)))
#else
#  define CCHECKSUM_CACHE_ALIGNED
#endif

/* Asks the processor to start fetching the memory at `address`, for writing, without
   waiting for it. Does nothing where the compiler has no way to say that. */
#if defined(__GNUC__)
#  define CCHECKSUM_CACHE_PREFETCH_FOR_WRITE(address) __builtin_prefetch((address), 1)
#else
#  define CCHECKSUM_CACHE_PREFETCH_FOR_WRITE(address) ((void)0)
#endif

/* Which protection the table needs. CCHECKSUM_CACHE_USE_PYATOMIC can be defined by hand to
   build the third variant with a compiler that would otherwise pick the second. */
#if !defined(Py_GIL_DISABLED)
#  define CCHECKSUM_CACHE_GUARD 0  /* none: the GIL serialises every access */
#elif !defined(CCHECKSUM_CACHE_USE_PYATOMIC) && defined(__STDC_VERSION__) \
    && __STDC_VERSION__ >= 201112L && !defined(__STDC_NO_ATOMICS__)
#  define CCHECKSUM_CACHE_GUARD 1  /* version counter, C11 atomics */
#  include <stdatomic.h>
#else
#  define CCHECKSUM_CACHE_GUARD 2  /* version counter, CPython's atomics (no C11 ones, as with MSVC) */
#endif

/* 1 while the table is in use. Written once, while the module is imported and before any
   function that reads it can be called, so it needs no protection of its own. */
static int cchecksum_cache_on = 1;


#if CCHECKSUM_CACHE_GUARD == 0

/* An unused slot is all zeros. That can never equal a key, because a key is 40 hex
   characters, so no separate "in use" flag is needed. */
typedef struct {
    unsigned char key[40];
    unsigned char hash[20];
    unsigned char unused[4];
} cchecksum_cache_slot;

typedef unsigned char cchecksum_cache_tag;
#  define CCHECKSUM_TAG_LOAD(p) (*(p))
#  define CCHECKSUM_TAG_STORE(p, v) (*(p) = (v))

#else

#if CCHECKSUM_CACHE_GUARD == 1
typedef _Atomic uint32_t cchecksum_cache_word;
typedef _Atomic unsigned char cchecksum_cache_tag;
#  define CCHECKSUM_TAG_LOAD(p) atomic_load_explicit((p), memory_order_relaxed)
#  define CCHECKSUM_TAG_STORE(p, v) atomic_store_explicit((p), (v), memory_order_relaxed)
#  define CCHECKSUM_LOAD_ACQUIRE(p) atomic_load_explicit((p), memory_order_acquire)
#  define CCHECKSUM_LOAD_RELAXED(p) atomic_load_explicit((p), memory_order_relaxed)
#  define CCHECKSUM_STORE_RELAXED(p, v) atomic_store_explicit((p), (v), memory_order_relaxed)
#  define CCHECKSUM_STORE_RELEASE(p, v) atomic_store_explicit((p), (v), memory_order_release)
#  define CCHECKSUM_COMPARE_EXCHANGE(p, expected, v) atomic_compare_exchange_strong((p), (expected), (v))
#  define CCHECKSUM_FENCE_ACQUIRE() atomic_thread_fence(memory_order_acquire)
#  define CCHECKSUM_FENCE_RELEASE() atomic_thread_fence(memory_order_release)
#else
/* These come with Python.h on every build that can run without the GIL (3.13 and later),
   implemented by CPython for each compiler it supports. */
typedef uint32_t cchecksum_cache_word;
typedef uint8_t cchecksum_cache_tag;
#  define CCHECKSUM_TAG_LOAD(p) _Py_atomic_load_uint8_relaxed(p)
#  define CCHECKSUM_TAG_STORE(p, v) _Py_atomic_store_uint8_relaxed((p), (v))
#  define CCHECKSUM_LOAD_ACQUIRE(p) _Py_atomic_load_uint32_acquire(p)
#  define CCHECKSUM_LOAD_RELAXED(p) _Py_atomic_load_uint32_relaxed(p)
#  define CCHECKSUM_STORE_RELAXED(p, v) _Py_atomic_store_uint32_relaxed((p), (v))
#  define CCHECKSUM_STORE_RELEASE(p, v) _Py_atomic_store_uint32_release((p), (v))
#  define CCHECKSUM_COMPARE_EXCHANGE(p, expected, v) _Py_atomic_compare_exchange_uint32((p), (expected), (v))
#  define CCHECKSUM_FENCE_ACQUIRE() _Py_atomic_fence_acquire()
#  define CCHECKSUM_FENCE_RELEASE() _Py_atomic_fence_release()
#endif

/* The same 60 bytes as above, held as 32-bit words so that each one can be read and written
   atomically on every platform, 32-bit ones included. words[0..9] are the key and
   words[10..14] the hash. version is 0 for a slot never written and odd while a writer is
   in the slot. */
typedef struct {
    cchecksum_cache_word version;
    cchecksum_cache_word words[15];
} cchecksum_cache_slot;

#endif

/* Fails to compile if a slot is not exactly one 64-byte cache line. */
typedef char cchecksum_cache_slot_must_be_64_bytes[(sizeof(cchecksum_cache_slot) == 64) ? 1 : -1];

static CCHECKSUM_CACHE_ALIGNED cchecksum_cache_slot cchecksum_cache_table[CCHECKSUM_CACHE_SLOTS];
static CCHECKSUM_CACHE_ALIGNED cchecksum_cache_tag cchecksum_cache_tags[CCHECKSUM_CACHE_SLOTS];


/*
 * Where an address goes: the upper 24 bits of the returned number, made from all 40
 * characters. Bits 8-23 are the slot (0 to CCHECKSUM_CACHE_SLOTS - 1) and bits 0-7 the tag.
 *
 * Each 8-character piece is multiplied by its own odd constant, the five products are
 * combined, and one more multiplication spreads the result so that its top bits, which are
 * the ones kept, depend on every character.
 *
 * The pieces are read in the machine's byte order, so the same address can land in a
 * different slot on a different kind of machine. That is fine: slots are never shared
 * between machines, and the comparison of all 40 characters decides what is a match.
 */
static inline uint32_t cchecksum_cache_position(const unsigned char* norm) {
    uint64_t piece[5];
    uint64_t mixed;

    memcpy(piece, norm, 40);
    mixed = (piece[0] * 0x9E3779B97F4A7C15ULL) ^ (piece[1] * 0xC2B2AE3D27D4EB4FULL)
          ^ (piece[2] * 0x165667B19E3779F9ULL) ^ (piece[3] * 0xD6E8FEB86659FD93ULL)
          ^ (piece[4] * 0xFF51AFD7ED558CCDULL);
    mixed ^= mixed >> 32;
    mixed *= 0xC4CEB9FE1A85EC53ULL;
    return (uint32_t)(mixed >> (64 - CCHECKSUM_CACHE_BITS - 8));
}


#if CCHECKSUM_CACHE_GUARD == 0

/* If the slot holds `norm`, copy its 20 hash bytes to `hash_out` and return 1. Otherwise 0. */
static inline int cchecksum_cache_get(const cchecksum_cache_slot* slot, const unsigned char* norm, unsigned char* hash_out) {
    if (memcmp(slot->key, norm, 40) != 0) {
        return 0;
    }
    memcpy(hash_out, slot->hash, 20);
    return 1;
}

/* Put `norm` and the first 20 bytes of `hash` in the slot, replacing what was there.
   Returns 1: here the slot is always written. */
static inline int cchecksum_cache_put(cchecksum_cache_slot* slot, const unsigned char* norm, const unsigned char* hash) {
    memcpy(slot->key, norm, 40);
    memcpy(slot->hash, hash, 20);
    return 1;
}

#else

/* If the slot holds `norm`, copy its 20 hash bytes to `hash_out` and return 1. Otherwise 0,
   which includes every case where another thread was writing the slot at the time. */
static inline int cchecksum_cache_get(cchecksum_cache_slot* slot, const unsigned char* norm, unsigned char* hash_out) {
    uint32_t copy[15];
    uint32_t before, after;
    int i;

    before = CCHECKSUM_LOAD_ACQUIRE(&slot->version);
    if (before == 0 || (before & 1)) {
        /* Never written, or a writer is in the slot right now. */
        return 0;
    }
    for (i = 0; i < 15; i++) {
        copy[i] = CCHECKSUM_LOAD_RELAXED(&slot->words[i]);
    }
    /* Keeps the second read of the version from being moved before the reads above. */
    CCHECKSUM_FENCE_ACQUIRE();
    after = CCHECKSUM_LOAD_RELAXED(&slot->version);
    if (after != before) {
        /* A writer got in while the slot was being copied, so the copy cannot be trusted. */
        return 0;
    }
    if (memcmp(copy, norm, 40) != 0) {
        return 0;
    }
    memcpy(hash_out, &copy[10], 20);
    return 1;
}

/* Put `norm` and the first 20 bytes of `hash` in the slot and return 1, unless another
   thread is writing the slot at this moment. In that case nothing is stored and 0 is
   returned, which only costs a later miss. */
static inline int cchecksum_cache_put(cchecksum_cache_slot* slot, const unsigned char* norm, const unsigned char* hash) {
    uint32_t fresh[15];
    uint32_t version;
    int i;

    version = CCHECKSUM_LOAD_RELAXED(&slot->version);
    if (version & 1) {
        return 0;
    }
    /* Odd from here on: readers ignore the slot, and no other writer can enter it. */
    if (!CCHECKSUM_COMPARE_EXCHANGE(&slot->version, &version, version + 1)) {
        return 0;
    }
    /* Keeps the writes below from becoming visible before the odd version does. */
    CCHECKSUM_FENCE_RELEASE();
    memcpy(fresh, norm, 40);
    memcpy(&fresh[10], hash, 20);
    for (i = 0; i < 15; i++) {
        CCHECKSUM_STORE_RELAXED(&slot->words[i], fresh[i]);
    }
    CCHECKSUM_STORE_RELEASE(&slot->version, version + 2);
    return 1;
}

#endif


/*
 * Write the Keccak-256 hash of the 40 lowercase hex characters at `norm` to `hash_out`,
 * which must have room for 32 bytes. Only the first 20 bytes are guaranteed to be written:
 * that is all a remembered address has, and all the caller reads.
 *
 * In a regular build this must be called with the GIL held (see "Threads" at the top).
 */
static inline void cchecksum_address_hash(const unsigned char* norm, unsigned char* hash_out) {
    uint32_t position, slot_index;
    cchecksum_cache_tag* tag_in_table;
    cchecksum_cache_slot* slot;
    unsigned char tag;

    if (!cchecksum_cache_on) {
        keccak_256_40(norm, hash_out);
        return;
    }
    position = cchecksum_cache_position(norm);
    slot_index = position >> 8;
    tag = (unsigned char)position;
    tag_in_table = &cchecksum_cache_tags[slot_index];
    slot = &cchecksum_cache_table[slot_index];

    if (CCHECKSUM_TAG_LOAD(tag_in_table) == tag && cchecksum_cache_get(slot, norm, hash_out)) {
        return;
    }
    /* Not in the table. The slot is about to be written, and its memory may be far from
       the processor's cache, so ask for it now: the hash takes long enough for it to arrive
       in the meantime. */
    CCHECKSUM_CACHE_PREFETCH_FOR_WRITE(slot);
    keccak_256_40(norm, hash_out);
    if (cchecksum_cache_put(slot, norm, hash_out)) {
        CCHECKSUM_TAG_STORE(tag_in_table, tag);
    }
}

#endif
