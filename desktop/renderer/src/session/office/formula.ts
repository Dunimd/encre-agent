/**
 * Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
 *
 * This file is part of Encre Agent.
 * The Encre Agent project belongs to the Dunimd Team.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * You may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 * 
 * DISCLAIMER: Users must comply with applicable AI regulations.
 * Non-compliance may result in service termination or legal liability.
 */

/**
 * Spreadsheet formula engine for the Office viewer's Excel app.
 *
 * A self-contained evaluator for the A1-style formula language Excel users
 * actually type: arithmetic (`+ - * / ^ %`), concatenation (`&`), comparisons
 * (`= <> < > <= >=`), absolute/mixed references (`$A$1`), ranges (`A1:C9`),
 * and a function library (SUM, AVERAGE, MIN, MAX, COUNT, COUNTA, COUNTIF,
 * SUMIF, ROUND/UP/DOWN, ABS, INT, SQRT, POWER, MOD, IF, IFERROR, AND, OR, NOT,
 * LEN, LEFT, RIGHT, MID, UPPER, LOWER, TRIM, CONCAT/CONCATENATE, VALUE).
 *
 * The engine is pure: the caller supplies a `FormulaHost` that resolves cell
 * literals and formulas, so the same code evaluates a sheet in the renderer
 * and in a plain Node process. Compiled formulas and evaluated cells are
 * cached per `Calc` instance; the grid creates one per recalculation pass.
 */

export type Scalar = number | string | boolean | null;

export type EvalResult = { ok: true; value: Scalar } | { ok: false; error: string };

/** Cell resolver supplied by the workbook model. */
export interface FormulaHost {
  /** Formula text WITHOUT the leading `=`; undefined for literal cells. */
  formulaOf(addr: string): string | undefined;
  /** Literal value of a non-formula cell (null when empty). */
  literalOf(addr: string): Scalar;
}

interface ErrVal {
  err: string;
}

interface RangeVal {
  __range: string;
}

type Val = Scalar | ErrVal | RangeVal;

interface Ref {
  c: number;
  r: number;
}

function isErr(v: Val | undefined): v is ErrVal {
  return !!v && typeof v === "object" && "err" in v;
}

function isRange(v: Val | undefined): v is RangeVal {
  return !!v && typeof v === "object" && "__range" in v;
}

/* ── Address helpers ──────────────────────────────────────────────── */

export function colToIndex(letters: string): number {
  let n = 0;
  for (const ch of letters.toUpperCase()) n = n * 26 + (ch.charCodeAt(0) - 64);
  return n - 1;
}

export function indexToCol(idx: number): string {
  let n = idx + 1;
  let s = "";
  while (n > 0) {
    const r = (n - 1) % 26;
    s = String.fromCharCode(65 + r) + s;
    n = Math.floor((n - 1) / 26);
  }
  return s;
}

export function addrOf(row: number, col: number): string {
  return `${indexToCol(col)}${row + 1}`;
}

const REF_RE = /^(\$?)([A-Za-z]{1,3})(\$?)(\d{1,7})$/;

/** Parse `A1` / `$B$3` into 0-based coordinates, or null. */
export function parseRef(text: string): Ref | null {
  const m = REF_RE.exec(text.trim());
  if (!m) return null;
  const c = colToIndex(m[2]);
  const r = parseInt(m[4], 10) - 1;
  if (c < 0 || r < 0 || c > 16383 || r > 1048575) return null;
  return { c, r };
}

/** Numeric display of a value in the general format (10 significant digits,
 *  so 0.1 + 0.2 reads 0.3 like Excel instead of 0.30000000000000004). */
export function formatNumber(v: number): string {
  if (!Number.isFinite(v)) return "#NUM!";
  if (Object.is(v, -0)) return "0";
  if (Number.isInteger(v) && Math.abs(v) < 1e15) return String(v);
  const rounded = parseFloat(v.toPrecision(10));
  if (Math.abs(rounded) >= 1e11 || (Math.abs(rounded) < 1e-9 && rounded !== 0)) {
    return rounded.toExponential(5).replace(/\.?0+e/, "E").replace("E+", "E+");
  }
  return String(rounded);
}

/* ── Tokenizer ────────────────────────────────────────────────────── */

type TokKind = "num" | "str" | "ref" | "ident" | "op" | "eof";

interface Tok {
  k: TokKind;
  v: string;
}

function tokenize(src: string): Tok[] {
  const out: Tok[] = [];
  let i = 0;
  const n = src.length;
  while (i < n) {
    const ch = src[i];
    if (/\s/.test(ch)) {
      i++;
      continue;
    }
    if (ch === '"') {
      let s = "";
      i++;
      while (i < n) {
        if (src[i] === '"') {
          if (src[i + 1] === '"') {
            s += '"';
            i += 2;
            continue;
          }
          i++;
          break;
        }
        s += src[i++];
      }
      out.push({ k: "str", v: s });
      continue;
    }
    const two = src.slice(i, i + 2);
    if (two === "<>" || two === "<=" || two === ">=") {
      out.push({ k: "op", v: two });
      i += 2;
      continue;
    }
    if ("+-*/^&%(),:=<>".includes(ch)) {
      out.push({ k: "op", v: ch });
      i++;
      continue;
    }
    const numMatch = /^(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?/.exec(src.slice(i));
    if (numMatch) {
      out.push({ k: "num", v: numMatch[0] });
      i += numMatch[0].length;
      continue;
    }
    const refMatch = /^\$?[A-Za-z]{1,3}\$?\d{1,7}(?![A-Za-z0-9_])/.exec(src.slice(i));
    if (refMatch) {
      out.push({ k: "ref", v: refMatch[0] });
      i += refMatch[0].length;
      continue;
    }
    const idMatch = /^[A-Za-z_][A-Za-z0-9_.]*/.exec(src.slice(i));
    if (idMatch) {
      out.push({ k: "ident", v: idMatch[0] });
      i += idMatch[0].length;
      continue;
    }
    // Unknown character: surface as a name error when evaluated.
    out.push({ k: "op", v: ch });
    i++;
  }
  out.push({ k: "eof", v: "" });
  return out;
}

/* ── AST ──────────────────────────────────────────────────────────── */

type Node =
  | { t: "lit"; v: Scalar }
  | { t: "ref"; addr: string }
  | { t: "range"; a: string; b: string }
  | { t: "un"; op: string; x: Node }
  | { t: "bin"; op: string; l: Node; r: Node }
  | { t: "call"; name: string; args: Node[] };

class Parser {
  private i = 0;
  constructor(private toks: Tok[]) {}

  private peek(): Tok {
    return this.toks[this.i];
  }

  private next(): Tok {
    return this.toks[this.i++];
  }

  private eat(op: string): boolean {
    const t = this.peek();
    if (t.k === "op" && t.v === op) {
      this.i++;
      return true;
    }
    return false;
  }

  parse(): Node {
    const node = this.compare();
    if (this.peek().k !== "eof") throw new FormulaError("#NAME?");
    return node;
  }

  private compare(): Node {
    let l = this.concat();
    for (;;) {
      const t = this.peek();
      if (t.k === "op" && ["=", "<>", "<", ">", "<=", ">="].includes(t.v)) {
        this.next();
        l = { t: "bin", op: t.v, l, r: this.concat() };
      } else return l;
    }
  }

  private concat(): Node {
    let l = this.additive();
    while (this.eat("&")) l = { t: "bin", op: "&", l, r: this.additive() };
    return l;
  }

  private additive(): Node {
    let l = this.multiplicative();
    for (;;) {
      const t = this.peek();
      if (t.k === "op" && (t.v === "+" || t.v === "-")) {
        this.next();
        l = { t: "bin", op: t.v, l, r: this.multiplicative() };
      } else return l;
    }
  }

  private multiplicative(): Node {
    let l = this.power();
    for (;;) {
      const t = this.peek();
      if (t.k === "op" && (t.v === "*" || t.v === "/")) {
        this.next();
        l = { t: "bin", op: t.v, l, r: this.power() };
      } else return l;
    }
  }

  private power(): Node {
    const base = this.unary();
    if (this.eat("^")) return { t: "bin", op: "^", l: base, r: this.power() };
    return base;
  }

  private unary(): Node {
    const t = this.peek();
    if (t.k === "op" && (t.v === "-" || t.v === "+")) {
      this.next();
      return { t: "un", op: t.v, x: this.unary() };
    }
    return this.postfix();
  }

  private postfix(): Node {
    let node = this.primary();
    while (this.eat("%")) node = { t: "un", op: "%", x: node };
    return node;
  }

  private primary(): Node {
    const t = this.next();
    if (t.k === "num") return { t: "lit", v: parseFloat(t.v) };
    if (t.k === "str") return { t: "lit", v: t.v };
    if (t.k === "ref") {
      if (this.eat(":")) {
        const end = this.next();
        if (end.k !== "ref") throw new FormulaError("#REF!");
        return { t: "range", a: t.v, b: end.v };
      }
      const ref = parseRef(t.v);
      if (!ref) throw new FormulaError("#REF!");
      return { t: "ref", addr: addrOf(ref.r, ref.c) };
    }
    if (t.k === "ident") {
      const up = t.v.toUpperCase();
      if (this.eat("(")) {
        const args: Node[] = [];
        if (!this.eat(")")) {
          do {
            args.push(this.compare());
          } while (this.eat(","));
          if (!this.eat(")")) throw new FormulaError("#VALUE!");
        }
        return { t: "call", name: up, args };
      }
      if (up === "TRUE") return { t: "lit", v: true };
      if (up === "FALSE") return { t: "lit", v: false };
      // Bare identifier like PI or an unknown name.
      if (up === "PI") return { t: "call", name: "PI", args: [] };
      throw new FormulaError("#NAME?");
    }
    if (t.k === "op" && t.v === "(") {
      const node = this.compare();
      if (!this.eat(")")) throw new FormulaError("#VALUE!");
      return node;
    }
    throw new FormulaError("#VALUE!");
  }
}

class FormulaError extends Error {
  constructor(public code: string) {
    super(code);
  }
}

const compiled = new Map<string, Node | FormulaError>();

function compile(formula: string): Node {
  let entry = compiled.get(formula);
  if (entry === undefined) {
    try {
      entry = new Parser(tokenize(formula)).parse();
    } catch (e) {
      entry = e instanceof FormulaError ? e : new FormulaError("#VALUE!");
    }
    compiled.set(formula, entry);
  }
  if (entry instanceof FormulaError) throw entry;
  return entry;
}

/* ── Value coercion ───────────────────────────────────────────────── */

function scalarNum(v: Scalar): number | null {
  if (v === null) return 0;
  if (typeof v === "number") return v;
  if (typeof v === "boolean") return v ? 1 : 0;
  const s = v.trim();
  if (s === "") return 0;
  const n = Number(s.endsWith("%") ? s.slice(0, -1) : s) / (s.endsWith("%") ? 100 : 1);
  return Number.isFinite(n) ? n : null;
}

function toText(v: Scalar): string {
  if (v === null) return "";
  if (typeof v === "boolean") return v ? "TRUE" : "FALSE";
  if (typeof v === "number") return formatNumber(v);
  return v;
}

function asScalar(v: Val): Scalar {
  if (isRange(v)) throw new FormulaError("#VALUE!");
  if (isErr(v)) throw new FormulaError(v.err);
  return v;
}

function asNum(v: Val): number {
  if (isRange(v)) throw new FormulaError("#VALUE!");
  if (isErr(v)) throw new FormulaError(v.err);
  const n = scalarNum(v);
  if (n === null) throw new FormulaError("#VALUE!");
  return n;
}

function asBool(v: Val): boolean {
  if (isRange(v)) throw new FormulaError("#VALUE!");
  if (isErr(v)) throw new FormulaError(v.err);
  if (typeof v === "boolean") return v;
  if (typeof v === "number") return v !== 0;
  if (v === null) return false;
  const up = v.trim().toUpperCase();
  if (up === "TRUE") return true;
  if (up === "FALSE") return false;
  const n = scalarNum(v);
  if (n !== null) return n !== 0;
  throw new FormulaError("#VALUE!");
}

/** Excel comparison order: numbers < text < booleans; blank adopts the other's type. */
function compareScalars(a: Scalar, b: Scalar): number {
  if (a === null && b === null) return 0;
  if (a === null) a = typeof b === "string" ? "" : typeof b === "boolean" ? false : 0;
  if (b === null) b = typeof a === "string" ? "" : typeof a === "boolean" ? false : 0;
  const rank = (v: Scalar): number => (typeof v === "number" ? 0 : typeof v === "string" ? 1 : 2);
  if (rank(a) !== rank(b)) return rank(a) - rank(b);
  if (typeof a === "number" && typeof b === "number") return a - b;
  if (typeof a === "boolean" && typeof b === "boolean") return Number(a) - Number(b);
  const sa = String(a).toLowerCase();
  const sb = String(b).toLowerCase();
  return sa < sb ? -1 : sa > sb ? 1 : 0;
}

/* ── Function library ─────────────────────────────────────────────── */

interface FnCtx {
  /** Cells of a canonical A1:B2 range. */
  range(id: string): Val[];
}

type Fn = (args: Val[], ctx: FnCtx) => Val;

function flatten(args: Val[], ctx: FnCtx): Val[] {
  const out: Val[] = [];
  for (const a of args) {
    if (isRange(a)) {
      for (const cell of ctx.range(a.__range)) out.push(cell);
    } else out.push(a);
  }
  return out;
}

/** Numbers inside ranges/args, Excel-style (text and blanks skipped). */
function numbersOf(args: Val[], ctx: FnCtx): number[] {
  const out: number[] = [];
  for (const a of args) {
    if (isRange(a)) {
      for (const v of ctx.range(a.__range)) {
        if (isErr(v)) throw new FormulaError(v.err);
        if (typeof v === "number") out.push(v);
      }
    } else if (isErr(a)) throw new FormulaError(a.err);
    else if (typeof a === "number") out.push(a);
    else if (typeof a === "boolean") out.push(a ? 1 : 0);
    else if (typeof a === "string" && a.trim() !== "" && Number.isFinite(Number(a))) out.push(Number(a));
  }
  return out;
}

function criteriaMatch(value: Val, criteria: Scalar): boolean {
  if (isRange(value) || isErr(value)) return false;
  const crit = toText(criteria).trim();
  const m = /^(<=|>=|<>|=|<|>)?\s*(.*)$/.exec(crit);
  const op = m?.[1] || "=";
  const rhs = m?.[2] ?? "";
  const rhsNum = rhs !== "" ? Number(rhs) : NaN;
  const lhsNum = typeof value === "number" ? value : typeof value === "string" && value.trim() !== "" ? Number(value) : NaN;
  if (op === "=" || op === "<>") {
    let eq: boolean;
    if (Number.isFinite(rhsNum) && Number.isFinite(lhsNum)) eq = lhsNum === rhsNum;
    else eq = toText(value).toLowerCase() === rhs.toLowerCase();
    return op === "=" ? eq : !eq;
  }
  if (!Number.isFinite(rhsNum) || !Number.isFinite(lhsNum)) return false;
  if (op === "<") return lhsNum < rhsNum;
  if (op === ">") return lhsNum > rhsNum;
  if (op === "<=") return lhsNum <= rhsNum;
  return lhsNum >= rhsNum;
}

function roundTo(v: number, digits: number, mode: "round" | "up" | "down"): number {
  const f = Math.pow(10, digits);
  const x = v * f;
  const r = mode === "round" ? Math.round(x) : mode === "up" ? (x >= 0 ? Math.ceil(x) : Math.floor(x)) : Math.floor(x >= 0 ? x : -Math.floor(-x));
  return r / f;
}

const FUNCTIONS: Record<string, Fn> = {
  PI: () => Math.PI,
  SUM: (a, c) => numbersOf(a, c).reduce((s, x) => s + x, 0),
  PRODUCT: (a, c) => numbersOf(a, c).reduce((s, x) => s * x, 1),
  AVERAGE: (a, c) => {
    const n = numbersOf(a, c);
    if (!n.length) throw new FormulaError("#DIV/0!");
    return n.reduce((s, x) => s + x, 0) / n.length;
  },
  MIN: (a, c) => {
    const n = numbersOf(a, c);
    return n.length ? Math.min(...n) : 0;
  },
  MAX: (a, c) => {
    const n = numbersOf(a, c);
    return n.length ? Math.max(...n) : 0;
  },
  COUNT: (a, c) => {
    let n = 0;
    for (const v of flatten(a, c)) if (typeof v === "number") n++;
    return n;
  },
  COUNTA: (a, c) => flatten(a, c).filter((v) => !isErr(v) && v !== null && v !== "").length,
  COUNTIF: (a, ctx) => {
    if (a.length < 2) throw new FormulaError("#VALUE!");
    const range = a[0];
    const cells = isRange(range) ? ctx.range(range.__range) : [asScalar(range)];
    const crit = asScalar(a[1]);
    return cells.filter((v) => !isErr(v) && criteriaMatch(v, crit)).length;
  },
  SUMIF: (a, ctx) => {
    if (a.length < 2) throw new FormulaError("#VALUE!");
    const range = a[0];
    const cells = isRange(range) ? ctx.range(range.__range) : [asScalar(range)];
    const crit = asScalar(a[1]);
    const sumCells = a.length >= 3 && isRange(a[2]) ? ctx.range(a[2].__range) : cells;
    let total = 0;
    cells.forEach((v, i) => {
      if (!isErr(v) && criteriaMatch(v, crit) && typeof sumCells[i] === "number") total += sumCells[i] as number;
    });
    return total;
  },
  ROUND: (a) => roundTo(asNum(a[0]), a.length > 1 ? asNum(a[1]) : 0, "round"),
  ROUNDUP: (a) => roundTo(asNum(a[0]), a.length > 1 ? asNum(a[1]) : 0, "up"),
  ROUNDDOWN: (a) => roundTo(asNum(a[0]), a.length > 1 ? asNum(a[1]) : 0, "down"),
  ABS: (a) => Math.abs(asNum(a[0])),
  INT: (a) => Math.floor(asNum(a[0])),
  SQRT: (a) => {
    const x = asNum(a[0]);
    if (x < 0) throw new FormulaError("#NUM!");
    return Math.sqrt(x);
  },
  POWER: (a) => Math.pow(asNum(a[0]), asNum(a[1])),
  MOD: (a) => {
    const y = asNum(a[1]);
    if (y === 0) throw new FormulaError("#DIV/0!");
    const x = asNum(a[0]);
    return x - y * Math.floor(x / y);
  },
  AND: (a, c) => flatten(a, c).filter((v) => v !== null).every((v) => asBool(v)),
  OR: (a, c) => flatten(a, c).filter((v) => v !== null).some((v) => asBool(v)),
  NOT: (a) => !asBool(a[0]),
  LEN: (a) => toText(asScalar(a[0])).length,
  LEFT: (a) => toText(asScalar(a[0])).slice(0, a.length > 1 ? Math.max(0, Math.trunc(asNum(a[1]))) : 1),
  RIGHT: (a) => {
    const s = toText(asScalar(a[0]));
    const n = a.length > 1 ? Math.max(0, Math.trunc(asNum(a[1]))) : 1;
    return n === 0 ? "" : s.slice(-n);
  },
  MID: (a) => {
    const s = toText(asScalar(a[0]));
    const start = Math.max(1, Math.trunc(asNum(a[1])));
    const len = Math.max(0, Math.trunc(asNum(a[2])));
    return s.slice(start - 1, start - 1 + len);
  },
  UPPER: (a) => toText(asScalar(a[0])).toUpperCase(),
  LOWER: (a) => toText(asScalar(a[0])).toLowerCase(),
  TRIM: (a) => toText(asScalar(a[0])).replace(/\s+/g, " ").trim(),
  CONCAT: (a, c) => flatten(a, c).map((v) => (isErr(v) || isRange(v) ? "" : toText(v))).join(""),
  CONCATENATE: (a) => a.map((v) => toText(asScalar(v))).join(""),
  VALUE: (a) => {
    const n = scalarNum(asScalar(a[0]));
    if (n === null) throw new FormulaError("#VALUE!");
    return n;
  },
};

/* ── Evaluator ────────────────────────────────────────────────────── */

const MAX_RANGE_CELLS = 200000;

/** A range argument held as its canonical `A1:B2` text. */
function rangeId(a: string, b: string): string {
  const ra = parseRef(a);
  const rb = parseRef(b);
  if (!ra || !rb) throw new FormulaError("#REF!");
  const r1 = Math.min(ra.r, rb.r);
  const r2 = Math.max(ra.r, rb.r);
  const c1 = Math.min(ra.c, rb.c);
  const c2 = Math.max(ra.c, rb.c);
  const count = (r2 - r1 + 1) * (c2 - c1 + 1);
  if (count > MAX_RANGE_CELLS) throw new FormulaError("#REF!");
  return `${addrOf(r1, c1)}:${addrOf(r2, c2)}`;
}

function expandRange(id: string): string[] {
  const m = /^(.+):(.+)$/.exec(id);
  if (!m) return [];
  const a = parseRef(m[1]);
  const b = parseRef(m[2]);
  if (!a || !b) return [];
  const out: string[] = [];
  for (let r = a.r; r <= b.r; r++) for (let c = a.c; c <= b.c; c++) out.push(addrOf(r, c));
  return out;
}

export interface Calc {
  /** Evaluate a formula (already stripped of `=`). */
  formula(src: string): EvalResult;
  /** Value of a cell address, following formulas with cycle detection.
   *  An error cell yields its code string (see `cellError`). */
  cell(addr: string): Scalar;
  /** Error code of an address, when the cell evaluated to an error. */
  cellError(addr: string): string | undefined;
}

export function createCalc(host: FormulaHost): Calc {
  const memo = new Map<string, Val>();
  const errors = new Map<string, string>();
  const visiting = new Set<string>();

  const rangeCells = (id: string): Val[] =>
    expandRange(id).map((a) => {
      try {
        return cellVal(a);
      } catch (e) {
        return { err: e instanceof FormulaError ? e.code : "#VALUE!" } as ErrVal;
      }
    });

  const cellVal = (addr: string): Val => {
    if (memo.has(addr)) return memo.get(addr) as Val;
    const f = host.formulaOf(addr);
    if (f === undefined) {
      const lit: Val = host.literalOf(addr);
      memo.set(addr, lit);
      return lit;
    }
    if (visiting.has(addr)) throw new FormulaError("#CYCLE!");
    visiting.add(addr);
    try {
      let out = evalNode(compile(f));
      if (isRange(out)) throw new FormulaError("#VALUE!");
      if (isErr(out)) {
        errors.set(addr, out.err);
        memo.set(addr, out);
        return out;
      }
      if (typeof out === "number" && !Number.isFinite(out)) {
        const e = { err: "#NUM!" };
        errors.set(addr, e.err);
        memo.set(addr, e);
        return e;
      }
      memo.set(addr, out);
      return out;
    } catch (e) {
      const err: ErrVal = { err: e instanceof FormulaError ? e.code : "#VALUE!" };
      errors.set(addr, err.err);
      memo.set(addr, err);
      return err;
    } finally {
      visiting.delete(addr);
    }
  };

  const evalNode = (node: Node): Val => {
    switch (node.t) {
      case "lit":
        return node.v;
      case "ref":
        return cellVal(node.addr);
      case "range":
        return { __range: rangeId(node.a, node.b) };
      case "un": {
        const x = evalNode(node.x);
        if (isErr(x)) throw new FormulaError(x.err);
        const n = asNum(x);
        if (node.op === "%") return n / 100;
        return node.op === "-" ? -n : n;
      }
      case "bin": {
        const l = evalNode(node.l);
        if (isErr(l)) throw new FormulaError(l.err);
        const r = evalNode(node.r);
        if (isErr(r)) throw new FormulaError(r.err);
        if (node.op === "&") return toText(asScalar(l)) + toText(asScalar(r));
        if (["=", "<>", "<", ">", "<=", ">="].includes(node.op)) {
          const cmp = compareScalars(asScalar(l), asScalar(r));
          switch (node.op) {
            case "=":
              return cmp === 0;
            case "<>":
              return cmp !== 0;
            case "<":
              return cmp < 0;
            case ">":
              return cmp > 0;
            case "<=":
              return cmp <= 0;
            default:
              return cmp >= 0;
          }
        }
        const a = asNum(l);
        const b = asNum(r);
        switch (node.op) {
          case "+":
            return a + b;
          case "-":
            return a - b;
          case "*":
            return a * b;
          case "/":
            if (b === 0) throw new FormulaError("#DIV/0!");
            return a / b;
          case "^":
            return Math.pow(a, b);
          default:
            throw new FormulaError("#VALUE!");
        }
      }
      case "call": {
        if (node.name === "IF") {
          if (node.args.length < 2) throw new FormulaError("#VALUE!");
          const cond = evalNode(node.args[0]);
          if (isErr(cond)) throw new FormulaError(cond.err);
          return asBool(cond) ? evalNode(node.args[1]) : node.args.length > 2 ? evalNode(node.args[2]) : false;
        }
        if (node.name === "IFERROR") {
          if (node.args.length < 2) throw new FormulaError("#VALUE!");
          try {
            const v = evalNode(node.args[0]);
            if (isErr(v)) return evalNode(node.args[1]);
            return v;
          } catch {
            return evalNode(node.args[1]);
          }
        }
        const fn = FUNCTIONS[node.name];
        if (!fn) throw new FormulaError("#NAME?");
        const args = node.args.map(evalNode);
        // Range-taking aggregations tolerate errors in their cells (COUNT,
        // COUNTA, COUNTIF, SUMIF ignore or match them); everything else
        // propagates the first error argument, Excel-style.
        if (!["COUNT", "COUNTA", "COUNTIF", "SUMIF", "CONCAT"].includes(node.name)) {
          for (const a of args) if (isErr(a)) throw new FormulaError(a.err);
        }
        const out = fn(args, { range: rangeCells });
        if (isErr(out)) throw new FormulaError(out.err);
        return out;
      }
    }
  };

  const formula = (src: string): EvalResult => {
    try {
      const res = evalNode(compile(src));
      if (isRange(res)) return { ok: false, error: "#VALUE!" };
      if (isErr(res)) return { ok: false, error: res.err };
      if (typeof res === "number" && !Number.isFinite(res)) return { ok: false, error: "#NUM!" };
      return { ok: true, value: res };
    } catch (e) {
      return { ok: false, error: e instanceof FormulaError ? e.code : "#VALUE!" };
    }
  };

  return {
    formula,
    cell: (addr) => {
      const v = cellVal(addr);
      return isErr(v) ? v.err : (v as Scalar);
    },
    cellError: (addr) => errors.get(addr),
  };
}

/**
 * Compute every formula cell of a sheet. `setComputed` receives the computed
 * value or error code for each formula address; only cells that actually hold
 * a formula are visited so literal-heavy sheets stay O(formulas).
 */
export function recalcSheet(
  formulaAddrs: Iterable<string>,
  host: FormulaHost,
  setComputed: (addr: string, value: Scalar, error: string | undefined) => void,
): void {
  const calc = createCalc(host);
  for (const addr of formulaAddrs) {
    const value = calc.cell(addr);
    setComputed(addr, value, calc.cellError(addr));
  }
}

/** Formula text (without `=`) when the raw input is a formula. */
export function formulaOfRaw(raw: string): string | undefined {
  return raw.startsWith("=") ? raw.slice(1) : undefined;
}