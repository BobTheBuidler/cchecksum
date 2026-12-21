#include "_keccak.h"

#include <stdint.h>

const unsigned char CKSUM_HEX_LOWER_MAP[256] = {
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0x30, 0x31, 0x32, 0x33, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0xFF, 0x61, 0x62, 0x63, 0x64, 0x65, 0x66, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0xFF, 0x61, 0x62, 0x63, 0x64, 0x65, 0x66, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
};

#define KECCAKF_ROUNDS 24

static const uint64_t keccakf_rndc[KECCAKF_ROUNDS] = {
    0x0000000000000001ULL, 0x0000000000008082ULL,
    0x800000000000808aULL, 0x8000000080008000ULL,
    0x000000000000808bULL, 0x0000000080000001ULL,
    0x8000000080008081ULL, 0x8000000000008009ULL,
    0x000000000000008aULL, 0x0000000000000088ULL,
    0x0000000080008009ULL, 0x000000008000000aULL,
    0x000000008000808bULL, 0x800000000000008bULL,
    0x8000000000008089ULL, 0x8000000000008003ULL,
    0x8000000000008002ULL, 0x8000000000000080ULL,
    0x000000000000800aULL, 0x800000008000000aULL,
    0x8000000080008081ULL, 0x8000000000008080ULL,
    0x0000000080000001ULL, 0x8000000080008008ULL
};

static inline uint64_t rotl64(uint64_t x, int s) {
    return (x << s) | (x >> (64 - s));
}

static inline uint64_t load64(const unsigned char* x) {
    return ((uint64_t)x[0]) | ((uint64_t)x[1] << 8) | ((uint64_t)x[2] << 16) |
           ((uint64_t)x[3] << 24) | ((uint64_t)x[4] << 32) |
           ((uint64_t)x[5] << 40) | ((uint64_t)x[6] << 48) |
           ((uint64_t)x[7] << 56);
}

static inline void store64(unsigned char* x, uint64_t u) {
    x[0] = (unsigned char)(u & 0xFF);
    x[1] = (unsigned char)((u >> 8) & 0xFF);
    x[2] = (unsigned char)((u >> 16) & 0xFF);
    x[3] = (unsigned char)((u >> 24) & 0xFF);
    x[4] = (unsigned char)((u >> 32) & 0xFF);
    x[5] = (unsigned char)((u >> 40) & 0xFF);
    x[6] = (unsigned char)((u >> 48) & 0xFF);
    x[7] = (unsigned char)((u >> 56) & 0xFF);
}

/*
 * Keccak-256 of exactly 40 bytes. Writes the 32-byte digest to `out`.
 *
 * The 25 words of Keccak state are held in local variables (s0..s24, word index = x + 5*y)
 * and one round of Keccak-f[1600] is written out in full below, then run 24 times. Every
 * word index and rotation amount is fixed in the source, so there are no lookup tables or
 * inner loops, and the compiler is free to keep the state in registers where it can.
 *
 * The input always fits one 136-byte block: the 40 message bytes fill words 0-4, the Keccak
 * padding byte 0x01 comes right after the message (lowest byte of word 5), the closing
 * padding bit 0x80 is the last byte of the block (highest byte of word 16), and every other
 * word starts at zero.
 *
 * Bytes are read and written one at a time through load64/store64, so the result does not
 * depend on the byte order of the machine.
 */
void keccak_256_40(const unsigned char* data, unsigned char* out) {
    uint64_t s0, s1, s2, s3, s4, s5, s6, s7, s8,
             s9, s10, s11, s12, s13, s14, s15, s16, s17,
             s18, s19, s20, s21, s22, s23, s24;
    uint64_t b0, b1, b2, b3, b4, b5, b6, b7, b8,
             b9, b10, b11, b12, b13, b14, b15, b16, b17,
             b18, b19, b20, b21, b22, b23, b24;
    uint64_t c0, c1, c2, c3, c4;
    uint64_t d0, d1, d2, d3, d4;
    int round;

    s0 = load64(data);
    s1 = load64(data + 8);
    s2 = load64(data + 16);
    s3 = load64(data + 24);
    s4 = load64(data + 32);
    s5 = 0x01;
    s16 = 0x8000000000000000ULL;
    s6 = s7 = s8 = s9 = s10 = s11 = s12 = s13 = s14 = 0;
    s15 = s17 = s18 = s19 = s20 = s21 = s22 = s23 = s24 = 0;

    for (round = 0; round < KECCAKF_ROUNDS; round++) {
        /* theta, step 1: the parity of each column of five words */
        c0 = s0 ^ s5 ^ s10 ^ s15 ^ s20;
        c1 = s1 ^ s6 ^ s11 ^ s16 ^ s21;
        c2 = s2 ^ s7 ^ s12 ^ s17 ^ s22;
        c3 = s3 ^ s8 ^ s13 ^ s18 ^ s23;
        c4 = s4 ^ s9 ^ s14 ^ s19 ^ s24;

        /* theta, step 2: what each column receives from its two neighbours */
        d0 = c4 ^ rotl64(c1, 1);
        d1 = c0 ^ rotl64(c2, 1);
        d2 = c1 ^ rotl64(c3, 1);
        d3 = c2 ^ rotl64(c4, 1);
        d4 = c3 ^ rotl64(c0, 1);

        /* theta, step 3, with rho and pi: mix that value in, rotate each word by its fixed
           amount and move it to its new position */
        b0 = s0 ^ d0;
        b1 = rotl64(s6 ^ d1, 44);
        b2 = rotl64(s12 ^ d2, 43);
        b3 = rotl64(s18 ^ d3, 21);
        b4 = rotl64(s24 ^ d4, 14);
        b5 = rotl64(s3 ^ d3, 28);
        b6 = rotl64(s9 ^ d4, 20);
        b7 = rotl64(s10 ^ d0, 3);
        b8 = rotl64(s16 ^ d1, 45);
        b9 = rotl64(s22 ^ d2, 61);
        b10 = rotl64(s1 ^ d1, 1);
        b11 = rotl64(s7 ^ d2, 6);
        b12 = rotl64(s13 ^ d3, 25);
        b13 = rotl64(s19 ^ d4, 8);
        b14 = rotl64(s20 ^ d0, 18);
        b15 = rotl64(s4 ^ d4, 27);
        b16 = rotl64(s5 ^ d0, 36);
        b17 = rotl64(s11 ^ d1, 10);
        b18 = rotl64(s17 ^ d2, 15);
        b19 = rotl64(s23 ^ d3, 56);
        b20 = rotl64(s2 ^ d2, 62);
        b21 = rotl64(s8 ^ d3, 55);
        b22 = rotl64(s14 ^ d4, 39);
        b23 = rotl64(s15 ^ d0, 41);
        b24 = rotl64(s21 ^ d1, 2);

        /* chi: combine each word with the next two in its row; iota: add the round constant */
        s0 = b0 ^ (~b1 & b2) ^ keccakf_rndc[round];
        s1 = b1 ^ (~b2 & b3);
        s2 = b2 ^ (~b3 & b4);
        s3 = b3 ^ (~b4 & b0);
        s4 = b4 ^ (~b0 & b1);
        s5 = b5 ^ (~b6 & b7);
        s6 = b6 ^ (~b7 & b8);
        s7 = b7 ^ (~b8 & b9);
        s8 = b8 ^ (~b9 & b5);
        s9 = b9 ^ (~b5 & b6);
        s10 = b10 ^ (~b11 & b12);
        s11 = b11 ^ (~b12 & b13);
        s12 = b12 ^ (~b13 & b14);
        s13 = b13 ^ (~b14 & b10);
        s14 = b14 ^ (~b10 & b11);
        s15 = b15 ^ (~b16 & b17);
        s16 = b16 ^ (~b17 & b18);
        s17 = b17 ^ (~b18 & b19);
        s18 = b18 ^ (~b19 & b15);
        s19 = b19 ^ (~b15 & b16);
        s20 = b20 ^ (~b21 & b22);
        s21 = b21 ^ (~b22 & b23);
        s22 = b22 ^ (~b23 & b24);
        s23 = b23 ^ (~b24 & b20);
        s24 = b24 ^ (~b20 & b21);
    }

    store64(out, s0);
    store64(out + 8, s1);
    store64(out + 16, s2);
    store64(out + 24, s3);
}
