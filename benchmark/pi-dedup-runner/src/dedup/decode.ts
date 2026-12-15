import type {Source} from "./cleaner.js";
import {indentation, matchKey, position, range, type Unit} from "./text.js";

const SAME = /^\[identical to (.+)\]$/s;
const LIKE = /^\[like (.+), except:$/s;
const REPEATED = /^\[previous line repeated (\d+) more times?\]$/;
// The body is split at \n, so a line's text may still hold \r or another terminator: the patterns take any character (s).
const POSITION = String.raw`(lines? \d+(?:-\d+)?(?: sentence \d+)?)`;
const AFTER = new RegExp(String.raw`^ after ${POSITION}, new: (.*)$`, "s");
const MISSING = new RegExp(String.raw`^ ${POSITION} missing here: (.*)$`, "s");
const CHANGED = new RegExp(String.raw`^ ${POSITION}: (.*)$`, "s");

/** What decoded and original text are compared by: a match key's sentences, so a long line split into sentence
 * units compares the same as the whole line shown verbatim. */
function pieces(key: string): string[] {
  return key.split(/(?<=[.!?]) /);
}

function positions(source: Source): Map<string, number> {
  source.positions ??= new Map(source.units.map((unit, index) => [position(unit), index]));
  return source.positions;
}

/** The units a range names in a source, if the range is written exactly as the cleaner writes it. */
function span(source: Source, middle: string): {first: number; last: number} | null {
  let first: number | undefined;
  let last: number | undefined;
  const whole = /^lines? (\d+)(?:-(\d+))?$/.exec(middle);
  if (whole) {
    const a = Number(whole[1]);
    const b = Number(whole[2] ?? whole[1]);
    first = source.units.findIndex((unit) => unit.a === a);
    for (let index = source.units.length - 1; index >= 0; index--) {
      if (source.units[index].b === b) {
        last = index;
        break;
      }
    }
  } else {
    const ends = middle.split(" to ");
    if (ends.length !== 2) return null;
    first = positions(source).get(ends[0]);
    last = positions(source).get(ends[1]);
  }
  if (first === undefined || last === undefined || first < 0 || last < first) return null;
  return range(source.units[first], source.units[last]) === middle ? {first, last} : null;
}

/** The one source and units a reference names, or null when none or more than one fits. */
function resolve(text: string, sources: Source[]): {source: Source; first: number; last: number} | null {
  const found: {source: Source; first: number; last: number}[] = [];
  for (const source of sources) {
    const head = source.name ? `${source.name} ` : "";
    if (text.length < head.length + source.suffix.length || !text.startsWith(head) || !text.endsWith(source.suffix)) continue;
    const units = span(source, text.slice(head.length, text.length - source.suffix.length));
    if (units) found.push({source, ...units});
  }
  return found.length === 1 ? found[0] : null;
}

/** A word-diffed line ("indent words [-old-][+new+] words") as the new line's match key. */
function changed(text: string): string {
  const indent = indentation(text);
  const rest = text.slice(indent.length).replace(/\[-(.*?)-\]/g, "").replace(/\[\+(.*?)\+\]/g, "$1");
  return indent + rest.split(" ").filter(Boolean).join(" ");
}

/** A [like ..., except: ...] block's units with every listed difference applied, or null if a line of it is not
 * one the cleaner writes for that range. */
function like(found: {source: Source; first: number; last: number}, except: string[]): string[] | null {
  const units: Unit[] = found.source.units.slice(found.first, found.last + 1);
  const kept: (string[] | null)[] = units.map((unit) => pieces(unit.key));
  const after: string[][] = units.map(() => []);
  const at = (where: string) => {
    const index = positions(found.source).get(where);
    return index !== undefined && index >= found.first && index <= found.last ? index - found.first : -1;
  };
  for (const line of except) {
    let match: RegExpExecArray | null;
    if ((match = AFTER.exec(line))) {
      const index = at(match[1]);
      if (index < 0) return null;
      after[index].push(...pieces(matchKey(match[2])));
    } else if ((match = MISSING.exec(line))) {
      const index = at(match[1]);
      if (index < 0 || units[index].text !== match[2]) return null;
      kept[index] = null;
    } else if ((match = CHANGED.exec(line))) {
      const index = at(match[1]);
      if (index < 0) return null;
      kept[index] = pieces(changed(match[2]));
    } else {
      return null;
    }
  }
  return units.flatMap((_, index) => [...(kept[index] ?? []), ...after[index]]);
}

/** The decoder: a cleaned body rebuilt, as match-key sentences, from its verbatim lines and the sources its
 * references name (`self` is the result's own lines, which "above" references name). A line that reads like a
 * reference but names no single source's range is taken as verbatim text, as the model would. */
export function decode(body: string, sources: Source[], self: Source): string[] {
  const all = [...sources, self];
  const lines = body.split("\n");
  const out: string[] = [];
  let previous: string[] | null = null;
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    let match: RegExpExecArray | null;
    if ((match = SAME.exec(line))) {
      const found = resolve(match[1], all);
      if (found) {
        out.push(...found.source.units.slice(found.first, found.last + 1).flatMap((unit) => pieces(unit.key)));
        previous = null;
        continue;
      }
    }
    if ((match = LIKE.exec(line))) {
      const end = lines.indexOf("]", i + 1);
      const found = resolve(match[1], all);
      const rebuilt = found && end > i ? like(found, lines.slice(i + 1, end)) : null;
      if (rebuilt) {
        out.push(...rebuilt);
        previous = null;
        i = end;
        continue;
      }
    }
    if ((match = REPEATED.exec(line)) && previous) {
      for (let r = 0; r < Number(match[1]); r++) out.push(...previous);
      previous = null;
      continue;
    }
    previous = pieces(matchKey(line));
    out.push(...previous);
  }
  return out;
}

function clip(text: string | undefined): string {
  if (text === undefined) return "nothing";
  return JSON.stringify(text.length > 80 ? `${text.slice(0, 77)}...` : text);
}

/** Throws, naming the result and the first place they differ, unless the body decodes to `list` (the result after
 * filler removal) by match keys: what every reference promises. */
export function verify(ref: string, body: string, list: Unit[], sources: Source[]): void {
  const self: Source = {order: sources.length, name: "", suffix: " above", units: list};
  const expected = list.flatMap((unit) => pieces(unit.key).map((piece) => ({piece, unit})));
  const got = decode(body, sources, self);
  for (let at = 0; at < Math.max(expected.length, got.length); at++) {
    if (expected[at]?.piece === got[at]) continue;
    const where = at < expected.length ? position(expected[at].unit) : "its end";
    throw new Error(`the decoder rebuilt ${ref} differently from its cleaned text, at ${where}: expected ${clip(expected[at]?.piece)}, got ${clip(got[at])}`);
  }
}
