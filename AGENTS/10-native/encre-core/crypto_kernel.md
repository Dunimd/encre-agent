# `native/crates/encre-core/src/crypto_kernel.rs`

| Field | Value |
|---|---|
| Size | 54 lines |
| Source | [crypto_kernel.rs](../../../native/crates/encre-core/src/crypto_kernel.rs) |

## PUBLIC — `pub` items

| Name | Declaration |
|---|---|
| `hkdf_sha256_extract` | `pub fn hkdf_sha256_extract(salt: &[u8], ikm: &[u8]) -> Vec<u8>` |
| `hkdf_sha256_expand` | `pub fn hkdf_sha256_expand(prk: &[u8], info: &[u8], length: usize) -> Result<Vec<u8>, String>` |

## INTERNAL — private items

| Name | Declaration |
|---|---|
| `HmacSha256` | `type HmacSha256 = Hmac<Sha256>;` |
