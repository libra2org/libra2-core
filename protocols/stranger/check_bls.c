// SPDX-License-Identifier: Apache-2.0
// Small binding for the installed blst library. Keys come from a trusted
// proof-of-possession committee. Never accept arbitrary signer-supplied keys.
#include <blst.h>
#include <stddef.h>
int check_committee(const unsigned char *keys, size_t count,
                    const unsigned char *sig, const unsigned char *message,
                    size_t size) {
    static const unsigned char dst[] = "BLS_SIG_BLS12381G2_XMD:SHA-256_SSWU_RO_POP_";
    if (count < 5 || count > 7) return 0;
    blst_p1 sum;
    blst_p1_affine pk;
    blst_p2_affine signature;
    for (size_t i = 0; i < count; i++) {
        if (blst_p1_uncompress(&pk, keys + i * 48) != BLST_SUCCESS ||
            !blst_p1_affine_in_g1(&pk) || blst_p1_affine_is_inf(&pk)) return 0;
        if (i == 0) blst_p1_from_affine(&sum, &pk);
        else blst_p1_add_or_double_affine(&sum, &sum, &pk);
    }
    blst_p1_to_affine(&pk, &sum);
    if (blst_p2_uncompress(&signature, sig) != BLST_SUCCESS ||
        !blst_p2_affine_in_g2(&signature) || blst_p2_affine_is_inf(&signature)) return 0;
    return blst_core_verify_pk_in_g1(&pk, &signature, 1, message, size,
         dst, sizeof(dst) - 1, NULL, 0) == BLST_SUCCESS;
}
