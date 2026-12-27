# `desktop/renderer/src/session/office/formula.ts`

| Field | Value |
|---|---|
| Size | 787 lines |
| Source | [formula.ts](../../../../../desktop/renderer/src/session/office/formula.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `Scalar` | type | `number \| string \| boolean \| null` | PUBLIC |
| `EvalResult` | type | `{ ok: true; value: Scalar } \| { ok: false; error: string }` | PUBLIC |
| `FormulaHost` | interface | `formulaOf(addr)`, `literalOf(addr)` | PUBLIC |
| `colToIndex` | function | `export function colToIndex(letters: string): number` | PUBLIC |
| `indexToCol` | function | `export function indexToCol(idx: number): string` | PUBLIC |
| `addrOf` | function | `export function addrOf(row: number, col: number): string` | PUBLIC |
| `parseRef` | function | `export function parseRef(text: string): Ref \| null` | PUBLIC |
| `formatNumber` | function | `export function formatNumber(v: number): string` | PUBLIC |
| `Calc` | interface | compiled-formula evaluator (one per recalc pass) | PUBLIC |
| `createCalc` | function | `export function createCalc(host: FormulaHost): Calc` | PUBLIC |
| `recalcSheet` | function | evaluates every formula cell of a sheet into `EvalResult` | PUBLIC |
| `formulaOfRaw` | function | `export function formulaOfRaw(raw: string): string \| undefined` | PUBLIC |

## Notes

- Pure engine: the caller supplies `FormulaHost` resolving literals and formulas, so the same
  code runs in the renderer and in Node (`D:\encre\tmp\js\formula_run.mjs`).
- Syntax: arithmetic (`+ - * / ^ %`), `&` concatenation, comparisons, absolute/mixed refs
  (`$A$1`), ranges (`A1:C9`). Functions: SUM, AVERAGE, MIN, MAX, COUNT, COUNTA, COUNTIF,
  SUMIF, ROUND/UP/DOWN, ABS, INT, SQRT, POWER, MOD, IF, IFERROR, AND, OR, NOT, LEN, LEFT,
  RIGHT, MID, UPPER, LOWER, TRIM, CONCAT/CONCATENATE, VALUE.
- Errors propagate as error values; `asScalar` throws `FormulaError(err)` when a range/err
  cannot coerce, and `criteriaMatch` treats ranges/errors as non-matching. `CONCAT` filters
  ranges.
- Compiled formulas and evaluated cells are cached per `Calc` instance; `recalcSheet`
  creates one per pass.