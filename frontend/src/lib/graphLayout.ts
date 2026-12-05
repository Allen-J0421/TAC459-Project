import type { Graph, GraphNode, NodeType } from "./types";

/* Reasoning-graph layout, left → right: one column per layer from the backend (networkx topological generations).
   Nodes have a fixed size (labels are clamped to two lines in CSS; the full text is in the detail panel), so rows
   can never overlap. These constants must match `.gnode` in styles.css. */
export const NODE_W = 220;
export const NODE_H = 72;
const ROW_GAP = 16;
const COL_GAP = 84;
/** Room for a column caption ("Evidence", "Laws", …) above a group of nodes. */
export const CAPTION_H = 30;

const PITCH = NODE_H + ROW_GAP;
const CAPTION: Record<NodeType, string> = { evidence: "Evidence", rule: "Laws", inference: "Inference", decision: "Decision" };

export interface Caption { id: string; x: number; y: number; label: string }
export interface GraphLayout {
  pos: Record<string, { x: number; y: number }>;
  captions: Caption[];
  width: number;
  height: number;
}

const mean = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length;

export function layoutGraph(graph: Graph): GraphLayout {
  const columns = new Map<number, GraphNode[]>();
  for (const n of graph.nodes) {
    if (!columns.has(n.layer)) columns.set(n.layer, []);
    columns.get(n.layer)!.push(n);
  }
  const preds: Record<string, string[]> = {};
  for (const e of graph.edges) (preds[e.target] ??= []).push(e.source);

  const pos: Record<string, { x: number; y: number }> = {};
  const captions: Caption[] = [];
  const colTops: { x: number; label: string }[] = [];

  [...columns.keys()].sort((a, b) => a - b).forEach((layer, ci) => {
    const x = ci * (NODE_W + COL_GAP);
    const col = columns.get(layer)!.slice().sort((a, b) => a.order - b.order);

    if (ci === 0) {
      // first column: the backend order (evidence by timestamp, then rules), with a captioned gap between type groups
      let y = 0;
      col.forEach((n, i) => {
        if (i > 0 && n.type !== col[i - 1].type) {
          y += CAPTION_H;
          captions.push({ id: `cap-${n.type}-${ci}`, x, y: y - CAPTION_H, label: CAPTION[n.type] });
        }
        pos[n.id] = { x, y };
        y += PITCH;
      });
      colTops.push({ x, label: CAPTION[col[0].type] });
      return;
    }

    // later columns: each node wants to sit level with the average of its inputs (straighter edges, fewer
    // crossings); then push apart top → bottom and re-centre the column on what it wanted.
    const fallback = mean(Object.values(pos).map((p) => p.y));
    const want = (n: GraphNode) => {
      const ys = (preds[n.id] ?? []).filter((p) => pos[p]).map((p) => pos[p].y);
      return ys.length ? mean(ys) : fallback;
    };
    const placed = col.map((n) => ({ n, want: want(n) })).sort((a, b) => a.want - b.want || a.n.order - b.n.order);
    const ys: number[] = [];
    placed.forEach((p, i) => ys.push(i === 0 ? p.want : Math.max(p.want, ys[i - 1] + PITCH)));
    const shift = mean(ys) - mean(placed.map((p) => p.want));
    placed.forEach((p, i) => (pos[p.n.id] = { x, y: ys[i] - shift }));
    colTops.push({ x, label: [...new Set(col.map((n) => CAPTION[n.type]))].join(" · ") });
  });

  // normalise so the topmost node sits just under the shared caption line at y = 0
  const ids = Object.keys(pos);
  if (!ids.length) return { pos, captions: [], width: 0, height: 0 };
  const top = Math.min(...ids.map((id) => pos[id].y)) - CAPTION_H;
  for (const id of ids) pos[id].y -= top;
  for (const c of captions) c.y -= top;
  colTops.forEach((c, i) => captions.unshift({ id: `cap-col-${i}`, x: c.x, y: 0, label: c.label }));

  return {
    pos,
    captions,
    width: Math.max(...ids.map((id) => pos[id].x)) + NODE_W,
    height: Math.max(...ids.map((id) => pos[id].y)) + NODE_H,
  };
}

/** Every node on a path through `id` (its ancestors and descendants), for highlighting one line of reasoning. */
export function chainThrough(graph: Graph, id: string): Set<string> {
  const out = new Set([id]);
  const walk = (forward: boolean) => {
    const seen = new Set([id]);
    const stack = [id];
    while (stack.length) {
      const cur = stack.pop()!;
      for (const e of graph.edges) {
        const [from, to] = forward ? [e.source, e.target] : [e.target, e.source];
        if (from === cur && !seen.has(to)) {
          seen.add(to);
          out.add(to);
          stack.push(to);
        }
      }
    }
  };
  walk(true); // descendants (toward the decision)
  walk(false); // ancestors (the evidence and Laws behind it)
  return out;
}
