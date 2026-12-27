# `desktop/renderer/src/core/crypto.ts`

| Field | Value |
|---|---|
| Size | 306 lines |
| Source | [crypto.ts](../../../../desktop/renderer/src/core/crypto.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `initCrypto` | function | `export async function initCrypto(): Promise<void> {` | PUBLIC |
| `encryptRaw` | function | `export async function encryptRaw(plain: Uint8Array): Promise<Uint8Array> {` | PUBLIC |
| `decryptRaw` | function | `export async function decryptRaw(packed: Uint8Array): Promise<Uint8Array> {` | PUBLIC |
| `encrypt` | function | `export async function encrypt(plaintext: string): Promise<string> {` | PUBLIC |
| `decrypt` | function | `export async function decrypt(ciphertext: string): Promise<string> {` | PUBLIC |
| `isReady` | function | `export function isReady(): boolean {` | PUBLIC |

## INTERNAL — non-exported functions

`hmacSha256`, `hkdfExpand`, `deriveWrappingKeyRaw`, `importWrappingKey`, `unwrapMasterKey`, `getRandomNonce`, `requireMasterKey`, `toBase64`, `fromBase64`
