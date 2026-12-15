import type {AgentMessage, AgentTool} from "@earendil-works/pi-agent-core";
import type {ImageContent, TextContent, ToolResultMessage} from "@earendil-works/pi-ai";
import {appendFileSync, writeFileSync} from "node:fs";
import {join} from "node:path";
import {type Mode, PARAMETERS} from "./config.js";
import {verify} from "./decode.js";
import {diff, wordDiff, wordJaccard} from "./diff.js";
import {terminal, transcript} from "./filler.js";
import {est, indentation, type Line, murmur3, position, range, rawLines, trivial, type Unit, units, words} from "./text.js";

/** Text the model has seen that a later tool result can point to: an earlier result (#N), the user's message, a
 * text the model sent as a tool call's argument, or the earlier lines of the result being cleaned ("" name). */
export interface Source {
  order: number;
  name: string;
  suffix: string;
  units: Unit[];
  // Each unit's index by its position as written ("line 5 sentence 2"), made when the decoder first needs it.
  positions?: Map<string, number>;
}

interface Chunk {
  source: Source;
  start: number;
  end: number;
  shingles: Set<string>;
}

/** Where R2 finds earlier chunks that a new chunk may nearly repeat. MinHash/LSH is the one now; a source matching
 * by meaning can be added beside it. A candidate only chooses what to diff against: the diff is exact. */
interface CandidateSource {
  add(chunk: Chunk): void;
  candidates(chunk: Chunk): Chunk[];
}

class MinHashLsh implements CandidateSource {
  private buckets = new Map<string, Chunk[]>();

  add(chunk: Chunk): void {
    for (const key of this.keys(chunk)) {
      const bucket = this.buckets.get(key);
      if (bucket) bucket.push(chunk);
      else this.buckets.set(key, [chunk]);
    }
  }

  /** The indexed chunks sharing a band with `chunk`, in the order they were indexed. */
  candidates(chunk: Chunk): Chunk[] {
    const found = new Set<Chunk>();
    for (const key of this.keys(chunk)) for (const other of this.buckets.get(key) ?? []) found.add(other);
    return [...found].sort((a, b) => a.source.order - b.source.order || a.start - b.start);
  }

  private keys(chunk: Chunk): string[] {
    if (!chunk.shingles.size) return [];
    const signature = new Array<number>(PARAMETERS.num_perm).fill(0xffffffff);
    for (const shingle of chunk.shingles) {
      const bytes = Buffer.from(shingle, "utf8");
      for (let p = 0; p < PARAMETERS.num_perm; p++) signature[p] = Math.min(signature[p], murmur3(bytes, p + 1));
    }
    return Array.from({length: PARAMETERS.bands}, (_, band) => `${band}:${signature.slice(band * PARAMETERS.rows, (band + 1) * PARAMETERS.rows).join(",")}`);
  }
}

/** A piece of a cleaned result: units shown as they are, or a reference block standing for `covered`. */
type Piece = {verbatim: Unit[]} | {block: string; covered: Unit[]} | {near: Near; covered: Unit[]};

interface Near {
  source: Source;
  start: number;
  end: number;
  except: string[];
  jaccard: number;
}

interface Stats {
  ref: string;
  tool_call_id: string;
  tool: string;
  eligible: boolean;
  raw_chars: number;
  raw_est: number;
  shown_est: number;
  filler_removed_est: number;
  exact_runs: number;
  exact_lines: number;
  near_blocks: number;
  near_lines: number;
  near_jaccard: number[];
  rle_lines: number;
  ms: number;
}

const TOTALS = ["raw_chars", "raw_est", "shown_est", "filler_removed_est", "exact_runs", "exact_lines", "near_blocks", "near_lines", "rle_lines"] as const;

function joined(covered: Unit[]): string {
  return covered.map((unit) => unit.text).join("\n");
}

function windowKey(list: Unit[], at: number): string {
  return list.slice(at, at + PARAMETERS.k).map((unit) => unit.key).join("\n");
}

function shingles(list: Unit[]): Set<string> {
  const found = words(joined(list));
  const size = found.length < PARAMETERS.shingle_k ? 1 : PARAMETERS.shingle_k;
  const set = new Set<string>();
  for (let i = 0; i + size <= found.length; i++) set.add(found.slice(i, i + size).join(" "));
  return set;
}

function jaccard(a: Set<string>, b: Set<string>): number {
  let shared = 0;
  for (const item of a) if (b.has(item)) shared++;
  return shared / (a.size + b.size - shared || 1);
}

/** Content-defined chunks of list[start, end): a chunk ends after a line whose key hash is 0 mod M once it has
 * chunk_min_lines, or at chunk_max_lines or chunk_max_tokens, so an edit moves boundaries only near it. */
function chunks(list: Unit[], start: number, end: number): [number, number][] {
  const found: [number, number][] = [];
  let from = start;
  let tokens = 0;
  for (let i = start; i < end; i++) {
    tokens += est(list[i].text);
    const length = i - from + 1;
    if ((length >= PARAMETERS.chunk_min_lines && murmur3(list[i].key, 0) % PARAMETERS.M === 0) || length >= PARAMETERS.chunk_max_lines || tokens >= PARAMETERS.chunk_max_tokens) {
      found.push([from, i + 1]);
      from = i + 1;
      tokens = 0;
    }
  }
  if (from < end) found.push([from, end]);
  return found;
}

function reference(source: Source, first: number, last: number): string {
  return `${source.name ? `${source.name} ` : ""}${range(source.units[first], source.units[last])}${source.suffix}`;
}

/** A result's label: its tool and what it acted on. */
function label(tool: string, args: Record<string, unknown>): string {
  const what = ["read", "edit", "write"].includes(tool) ? String(args.path ?? "") : tool === "bash" ? String(args.command ?? "").split("\n")[0] : JSON.stringify(args).slice(0, 60);
  const text = `${tool}: ${what}`;
  return text.length > 70 ? `${text.slice(0, 67)}...` : text;
}

/** The string arguments of a tool call long enough to be pointed to, each with the name of its nearest key. */
function argumentTexts(value: unknown, key: string, found: [string, string][] = []): [string, string][] {
  if (typeof value === "string" && est(value) >= PARAMETERS.min_run_tokens) found.push([key, value]);
  else if (Array.isArray(value)) value.forEach((item) => argumentTexts(item, key, found));
  else if (value && typeof value === "object") for (const [name, item] of Object.entries(value)) argumentTexts(item, name, found);
  return found;
}

function textOf(message: ToolResultMessage): string {
  return message.content.filter((part): part is TextContent => part.type === "text").map((part) => part.text).join("\n");
}

/** The context cleaner (README.md, "A run"; the handoff's sections 3-4): pi-agent-core's transformContext. Before
 * every model call it gives each tool result, once and only against what came before it, its cleaned text, kept by
 * tool call id and sent the same on every later call, so the request only grows at its end and the provider's prefix
 * cache keeps working. The agent's own messages stay raw: the runner reports raw results and recall returns them. */
export class Cleaner {
  failure: string | null = null;
  private readonly repeats: boolean;
  private readonly filler: boolean;
  private seen: {role: string; id?: string}[] = [];
  private shown = new Map<string, ToolResultMessage>();
  private originals = new Map<string, string>();
  private calls = new Map<string, {name: string; arguments: Record<string, unknown>}>();
  private results = 0;
  private sources: Source[] = [];
  private windows = new Map<string, {source: Source; at: number}[]>();
  private lsh: CandidateSource = new MinHashLsh();
  private totals: Record<string, number> = {results: 0, eligible: 0, recall_calls: 0};

  constructor(private readonly mode: Exclude<Mode, "off">, private readonly raw: string, private readonly onFailure: () => void) {
    this.repeats = mode === "repeats" || mode === "both";
    this.filler = mode === "filler" || mode === "both";
    for (const name of TOTALS) this.totals[name] = 0;
  }

  /** transformContext must not throw (pi-agent-core's contract), so a failure is kept, the run aborted, and the
   * runner fails it with dedup_error: the aborted call sends nothing, and no uncleaned text goes on. */
  transform = async (messages: AgentMessage[]): Promise<AgentMessage[]> => {
    if (this.failure) return messages;
    try {
      if (messages.length < this.seen.length || this.seen.some((seen, index) => {
        const message = messages[index] as {role: string; toolCallId?: string};
        return message.role !== seen.role || message.toolCallId !== seen.id;
      })) {
        throw new Error("the agent's messages changed before their end, which the cleaner never expects (it only appends)");
      }
      for (const message of messages.slice(this.seen.length)) {
        this.take(message);
        const {role, toolCallId} = message as {role: string; toolCallId?: string};
        this.seen.push({role, id: toolCallId});
      }
      return messages.map((message) => (message as {role: string}).role === "toolResult" ? this.shown.get((message as ToolResultMessage).toolCallId) ?? message : message);
    } catch (error) {
      this.failure = error instanceof Error ? error.stack ?? error.message : String(error);
      this.onFailure();
      return messages;
    }
  };

  private take(message: AgentMessage): void {
    const role = (message as {role: string}).role;
    if (role === "user") {
      const content = (message as {content: string | (TextContent | ImageContent)[]}).content;
      const text = typeof content === "string" ? content : content.filter((part): part is TextContent => part.type === "text").map((part) => part.text).join("\n");
      if (this.repeats) this.index("the user's message", "", units(rawLines(text)));
    } else if (role === "assistant") {
      for (const part of (message as {content: {type: string; id?: string; name?: string; arguments?: Record<string, unknown>}[]}).content) {
        if (part.type === "toolCall") this.calls.set(part.id!, {name: part.name!, arguments: part.arguments ?? {}});
      }
    } else if (role === "toolResult") {
      this.result(message as ToolResultMessage);
    }
  }

  private index(name: string, suffix: string, list: Unit[]): void {
    const source: Source = {order: this.sources.length, name, suffix, units: list};
    this.sources.push(source);
    for (let at = 0; at + PARAMETERS.k <= list.length; at++) {
      if (trivial(list[at])) continue;
      const key = windowKey(list, at);
      const entries = this.windows.get(key);
      if (entries) entries.push({source, at});
      else this.windows.set(key, [{source, at}]);
    }
    for (const [start, end] of chunks(list, 0, list.length)) this.lsh.add({source, start, end, shingles: shingles(list.slice(start, end))});
  }

  private result(message: ToolResultMessage): void {
    const started = performance.now();
    const ref = `#${++this.results}`;
    const raw = textOf(message);
    this.originals.set(ref, raw);
    const call = this.calls.get(message.toolCallId) ?? {name: message.toolName, arguments: {}};
    const recall = message.toolName === "recall";
    const eligible = !recall && est(raw) >= PARAMETERS.min_result_tokens;
    const stats: Stats = {
      ref, tool_call_id: message.toolCallId, tool: message.toolName, eligible, raw_chars: raw.length, raw_est: est(raw), shown_est: est(raw),
      filler_removed_est: 0, exact_runs: 0, exact_lines: 0, near_blocks: 0, near_lines: 0, near_jaccard: [], rle_lines: 0, ms: 0,
    };
    if (this.repeats && !recall) {
      for (const [key, text] of argumentTexts(call.arguments, "content")) this.index(`the ${key} you sent in call ${ref}`, "", units(rawLines(text)));
    }
    if (eligible) {
      const lines = this.filler ? transcript(terminal(raw)) ?? terminal(raw) : rawLines(raw);
      const found: Stats = {...stats, near_jaccard: []};
      if (this.filler) found.filler_removed_est = est(raw) - est(lines.map((line) => line.text).join("\n"));
      const list = units(lines);
      const body = this.render(this.repeats ? this.encode(list, found) : [{verbatim: list}], lines, found);
      if (this.repeats) verify(ref, body, list, this.sources);
      // Cleaning is sent only when it is shorter with its header; else the result goes as it is (its statistics
      // count nothing removed) and later references point to its raw lines.
      const shortened = `[${ref} shortened by context-dedup; recall("${ref}") returns it in full]\n${body}`;
      const sent = body !== raw && est(shortened) < est(raw);
      if (sent) Object.assign(stats, found);
      const text = sent ? shortened : this.repeats && PARAMETERS.label_results ? `[${ref}]\n${raw}` : raw;
      if (text !== raw) {
        const images = message.content.filter((part): part is ImageContent => part.type === "image");
        this.shown.set(message.toolCallId, {...message, content: [{type: "text", text}, ...images]});
      }
      stats.shown_est = est(text);
      if (this.repeats) this.index(ref, ` (${label(call.name, call.arguments)})`, sent ? list : units(rawLines(raw)));
    } else if (this.repeats && !recall) {
      this.index(ref, ` (${label(call.name, call.arguments)})`, units(rawLines(raw)));
    }
    stats.ms = Math.round((performance.now() - started) * 10) / 10;
    this.totals.results++;
    if (eligible) this.totals.eligible++;
    if (recall) this.totals.recall_calls++;
    for (const name of TOTALS) this.totals[name] += stats[name];
    appendFileSync(join(this.raw, "dedup.jsonl"), `${JSON.stringify(stats)}\n`);
  }

  /** R1 then R2: the result's units, with stretches seen before replaced by references. */
  private encode(list: Unit[], stats: Stats): Piece[] {
    const self: Source = {order: this.sources.length, name: "", suffix: " above", units: list};
    const local = new Map<string, number[]>();
    const pieces: Piece[] = [];
    let pending: Unit[] = [];
    const flush = () => {
      if (pending.length) pieces.push(...this.near(pending, stats));
      pending = [];
    };
    let indexed = 0;
    for (let i = 0; i < list.length; ) {
      // The result's own earlier lines, before i, can be pointed to too.
      for (; indexed + PARAMETERS.k <= i; indexed++) {
        if (trivial(list[indexed])) continue;
        const key = windowKey(list, indexed);
        const entries = local.get(key);
        if (entries) entries.push(indexed);
        else local.set(key, [indexed]);
      }
      // A line repeating the one before it is R3's, so no reference starts there and its run collapses whole.
      const run = i > 0 && list[i].text === list[i - 1].text ? null : this.exact(list, i, self, local);
      if (!run) {
        pending.push(list[i++]);
        continue;
      }
      flush();
      const covered = list.slice(i, i + run.length);
      pieces.push({block: `[same as ${reference(run.source, run.at, run.at + run.length - 1)}]`, covered});
      stats.exact_runs++;
      stats.exact_lines += new Set(covered.map((unit) => unit.line)).size;
      i += run.length;
    }
    flush();
    return pieces;
  }

  /** R1: the longest run starting at i that some source holds exactly (by match keys), at least k lines and
   * min_run_tokens; on a tie the earliest source, then the earliest line. */
  private exact(list: Unit[], i: number, self: Source, local: Map<string, number[]>): {source: Source; at: number; length: number} | null {
    if (i + PARAMETERS.k > list.length || trivial(list[i])) return null;
    const key = windowKey(list, i);
    const candidates = [...(this.windows.get(key) ?? []), ...(local.get(key) ?? []).map((at) => ({source: self, at}))];
    let best: {source: Source; at: number; length: number} | null = null;
    for (const {source, at} of candidates) {
      // The same result's lines are pointed to only up to the line before i.
      const limit = source === self ? i : source.units.length;
      let length = 0;
      while (i + length < list.length && at + length < limit && list[i + length].key === source.units[at + length].key) length++;
      if (length >= PARAMETERS.k && (!best || length > best.length)) best = {source, at, length};
    }
    return best && est(joined(list.slice(i, i + best.length))) >= PARAMETERS.min_run_tokens ? best : null;
  }

  /** R2: a stretch R1 left, chunk by chunk, each replaced by an earlier chunk it nearly repeats and the exact
   * differences, when that is short enough. */
  private near(stretch: Unit[], stats: Stats): Piece[] {
    if (est(joined(stretch)) < PARAMETERS.min_run_tokens) return [{verbatim: stretch}];
    const pieces: Piece[] = [];
    for (const [start, end] of chunks(stretch, 0, stretch.length)) {
      const part = stretch.slice(start, end);
      const chunk: Chunk = {source: {order: this.sources.length, name: "", suffix: "", units: part}, start: 0, end: part.length, shingles: shingles(part)};
      let best: {chunk: Chunk; jaccard: number} | null = null;
      for (const candidate of this.lsh.candidates(chunk)) {
        const similarity = jaccard(chunk.shingles, candidate.shingles);
        if (similarity >= PARAMETERS.jaccard_min && (!best || similarity > best.jaccard)) best = {chunk: candidate, jaccard: similarity};
      }
      pieces.push(...(best ? this.diffed(part, best.chunk, best.jaccard) : [{verbatim: part}]));
    }
    // Adjacent blocks pointing to contiguous lines of one source become one.
    const merged: Piece[] = [];
    for (const piece of pieces) {
      const last = merged.at(-1);
      if (last && "near" in last && "near" in piece && last.near.source === piece.near.source && last.near.end + 1 === piece.near.start) {
        merged[merged.length - 1] = {
          near: {...last.near, end: piece.near.end, except: [...last.near.except, ...piece.near.except], jaccard: Math.min(last.near.jaccard, piece.near.jaccard)},
          covered: [...last.covered, ...piece.covered],
        };
      } else {
        merged.push(piece);
      }
    }
    for (const piece of merged) {
      if (!("near" in piece)) continue;
      stats.near_blocks++;
      stats.near_lines += new Set(piece.covered.map((unit) => unit.line)).size;
      stats.near_jaccard.push(Math.round(piece.near.jaccard * 1000) / 1000);
    }
    return merged;
  }

  /** A chunk against the candidate's region (the candidate widened by the chunk's length each side, then trimmed
   * to its first and last matched lines): the matched part as a block listing every difference, the chunk's lines
   * before and after it as they are. A chunk not worth encoding comes back verbatim. */
  private diffed(part: Unit[], candidate: Chunk, similarity: number): Piece[] {
    const source = candidate.source.units;
    const low = Math.max(0, candidate.start - part.length);
    const high = Math.min(source.length, candidate.end + part.length);
    const ops = diff(source.slice(low, high).map((unit) => unit.key), part.map((unit) => unit.key));
    const first = ops.findIndex((op) => op.kind === "same");
    let last = ops.length - 1;
    while (last > first && ops[last].kind !== "same") last--;
    if (first < 0) return [{verbatim: part}];
    const except: string[] = [];
    let before = source[low + (ops[first] as {i: number}).i];
    for (let at = first; at <= last; ) {
      const op = ops[at];
      if (op.kind === "same") {
        before = source[low + op.i];
        at++;
        continue;
      }
      const removed: Unit[] = [];
      const added: Unit[] = [];
      for (; ops[at].kind !== "same"; at++) {
        const step = ops[at];
        if (step.kind === "del") removed.push(source[low + step.i]);
        else if (step.kind === "ins") added.push(part[step.j]);
      }
      removed.forEach((old, index) => {
        const now = added[index];
        // A word diff only between lines of one indentation: a re-indented line is written out whole.
        const indent = indentation(old.key);
        if (now && indent === indentation(now.key) && wordJaccard(old.key.trimStart(), now.key.trimStart()) >= 0.5) {
          except.push(` ${position(old)}: ${indent}${wordDiff(old.key.trimStart(), now.key.trimStart())}`);
        } else {
          except.push(` ${position(old)} missing here: ${old.text}`);
          if (now) except.push(` after ${position(old)}, new: ${now.text}`);
        }
      });
      const anchor = removed.at(-1) ?? before;
      for (const now of added.slice(removed.length)) except.push(` after ${position(anchor)}, new: ${now.text}`);
    }
    const start = low + (ops[first] as {i: number}).i;
    const end = low + (ops[last] as {i: number}).i;
    const from = (ops[first] as {j: number}).j;
    const to = (ops[last] as {j: number}).j;
    const near: Near = {source: candidate.source, start, end, except, jaccard: similarity};
    const covered = part.slice(from, to + 1);
    const size = est(joined(covered));
    const encoded = est(this.nearBlock(near));
    if (encoded > PARAMETERS.max_encoded_ratio * size || size - encoded < PARAMETERS.min_run_tokens) return [{verbatim: part}];
    return [
      ...(from > 0 ? [{verbatim: part.slice(0, from)}] : []),
      {near, covered},
      ...(to + 1 < part.length ? [{verbatim: part.slice(to + 1)}] : []),
    ];
  }

  private nearBlock(near: Near): string {
    const where = reference(near.source, near.start, near.end);
    return near.except.length ? [`[like ${where}, except:`, ...near.except, "]"].join("\n") : `[same as ${where}]`;
  }

  /** The pieces as text: verbatim lines as shown (a long line whole when all its sentences are verbatim), with R3
   * on them: a line repeated on the next r lines, the run at least rle_min_tokens, shown once and counted. */
  private render(pieces: Piece[], lines: Line[], stats: Stats): string {
    const out: string[] = [];
    for (const piece of pieces) {
      if ("block" in piece) {
        out.push(piece.block);
        continue;
      }
      if ("near" in piece) {
        out.push(this.nearBlock(piece.near));
        continue;
      }
      const list = piece.verbatim;
      for (let i = 0; i < list.length; ) {
        const unit = list[i];
        if (unit.sub) {
          let j = i;
          while (j < list.length && list[j].line === unit.line) j++;
          out.push(j - i === unit.subs ? lines[unit.line].text : list.slice(i, j).map((each) => each.text).join(" "));
          i = j;
          continue;
        }
        let j = i + 1;
        if (this.repeats) while (j < list.length && !list[j].sub && list[j].text === unit.text) j++;
        const repeated = j - i - 1;
        out.push(unit.text);
        if (repeated && est(joined(list.slice(i, j))) >= PARAMETERS.rle_min_tokens) {
          out.push(`[previous line repeated ${repeated} more time${repeated === 1 ? "" : "s"}]`);
          stats.rle_lines += repeated;
          i = j;
        } else {
          i++;
        }
      }
    }
    return out.join("\n");
  }

  /** The recall tool: an earlier tool result's original text, or lines of it, exactly. */
  recallTool(): AgentTool {
    return {
      name: "recall",
      label: "recall",
      description: "Return the original, full text of an earlier tool result (or a line range of it) that was shortened with references like [same as #4 lines 1-212]. Use it only when you need exact text a reference does not show.",
      parameters: {
        type: "object",
        properties: {
          ref: {type: "string", description: "The tool result, as #N"},
          start_line: {type: "integer", minimum: 1, description: "The first line to return (1-based)"},
          end_line: {type: "integer", minimum: 1, description: "The last line to return (inclusive)"},
        },
        required: ["ref"],
        additionalProperties: false,
      },
      execute: async (_id, params) => {
        const {ref, start_line, end_line} = params as {ref: string; start_line?: number; end_line?: number};
        const original = this.originals.get(ref);
        if (original === undefined) throw new Error(`there is no tool result ${JSON.stringify(ref)}: the results so far are #1 to #${this.results}`);
        const lines = original.split("\n");
        const start = start_line ?? 1;
        const end = end_line ?? lines.length;
        if (!Number.isInteger(start) || !Number.isInteger(end) || start < 1 || end < start || end > lines.length) {
          throw new Error(`lines ${start}-${end} are not a range of ${ref}, which has lines 1-${lines.length}`);
        }
        return {content: [{type: "text", text: lines.slice(start - 1, end).join("\n")}], details: undefined};
      },
    } as AgentTool;
  }

  /** dedup.summary.json: the mode, the parameters and the run's totals. */
  summarize(): void {
    writeFileSync(join(this.raw, "dedup.summary.json"), JSON.stringify({mode: this.mode, parameters: PARAMETERS, totals: this.totals, failure: this.failure}, null, 2));
  }
}
