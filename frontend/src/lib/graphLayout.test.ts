import { describe, expect, it } from "vitest";
import { CAPTION_H, NODE_H, NODE_W, chainThrough, layoutGraph } from "./graphLayout";
import type { Graph, GraphNode, NodeType, Relation } from "./types";

type Spec = [id: string, type: NodeType, layer: number, order: number];

function graph(specs: Spec[], edges: [string, string, Relation][]): Graph {
  const nodes: GraphNode[] = specs.map(([id, type, layer, order]) => ({
    id, type, layer, order, label: id, detail: "", timestamp_s: null, view: null, rule_id: null, confidence: 0.7, unverified: false,
  }));
  return { nodes, edges: edges.map(([source, target, relation]) => ({ source, target, relation })), warnings: [], fallback: false };
}

// shape of a real Gemini case: 4 evidence + 2 Laws → 2 inferences → decision, e1 feeding the second inference
const tackle = graph(
  [["e1", "evidence", 0, 0], ["e2", "evidence", 0, 1], ["e3", "evidence", 0, 2], ["e4", "evidence", 0, 3],
   ["r1", "rule", 0, 4], ["r2", "rule", 0, 5], ["i1", "inference", 1, 0], ["i2", "inference", 1, 1], ["decision", "decision", 2, 0]],
  [["e1", "i2", "supports"], ["e2", "i1", "supports"], ["e3", "i1", "supports"], ["e4", "i1", "supports"],
   ["r1", "i1", "applies_to"], ["r2", "i1", "applies_to"], ["i1", "decision", "leads_to"], ["i2", "decision", "leads_to"]],
);

// a deeper, wider graph: inferences on two layers and many inputs
const big = graph(
  [...Array.from({ length: 7 }, (_, i): Spec => [`e${i}`, "evidence", 0, i]),
   ...Array.from({ length: 4 }, (_, i): Spec => [`r${i}`, "rule", 0, 7 + i]),
   ["i0", "inference", 1, 0], ["i1", "inference", 1, 1], ["i2", "inference", 1, 2], ["i3", "inference", 1, 3],
   ["j0", "inference", 2, 0], ["decision", "decision", 3, 0]],
  [["e0", "i3", "supports"], ["e1", "i0", "supports"], ["e2", "i0", "contradicts"], ["e3", "i1", "supports"],
   ["e4", "i1", "supports"], ["e5", "i2", "supports"], ["e6", "i2", "supports"], ["r0", "i0", "applies_to"],
   ["r1", "i1", "applies_to"], ["r2", "i2", "applies_to"], ["r3", "i3", "applies_to"], ["i0", "j0", "leads_to"],
   ["i1", "j0", "leads_to"], ["i2", "decision", "leads_to"], ["i3", "decision", "leads_to"], ["j0", "decision", "leads_to"]],
);

type Box = { id: string; x: number; y: number; w: number; h: number };
const overlaps = (a: Box, b: Box) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

function boxes(g: Graph): Box[] {
  const L = layoutGraph(g);
  return [
    ...g.nodes.map((n) => ({ id: n.id, ...L.pos[n.id], w: NODE_W, h: NODE_H })),
    ...L.captions.map((c) => ({ id: c.id, x: c.x, y: c.y, w: NODE_W, h: CAPTION_H - 4 })),
  ];
}

describe("layoutGraph", () => {
  it.each([["tackle", tackle], ["big", big]])("never overlaps nodes or captions (%s)", (_, g) => {
    const all = boxes(g);
    for (let i = 0; i < all.length; i++)
      for (let j = i + 1; j < all.length; j++) expect(overlaps(all[i], all[j]), `${all[i].id} vs ${all[j].id}`).toBe(false);
  });

  it("flows left to right by layer and fits inside its reported size", () => {
    const L = layoutGraph(big);
    for (const e of big.edges) expect(L.pos[e.source].x).toBeLessThan(L.pos[e.target].x);
    for (const p of Object.values(L.pos)) {
      expect(p.y).toBeGreaterThanOrEqual(CAPTION_H);
      expect(p.x + NODE_W).toBeLessThanOrEqual(L.width);
      expect(p.y + NODE_H).toBeLessThanOrEqual(L.height);
    }
  });

  it("puts an inference level with its inputs, so edges do not cross", () => {
    const L = layoutGraph(tackle);
    // i2 is fed only by e1 (the top evidence row) → it sits above i1, which the other inputs feed
    expect(L.pos.i2.y).toBeLessThan(L.pos.i1.y);
    expect(L.pos.i2.y).toBe(L.pos.e1.y);
  });

  it("captions the evidence and Laws groups of the first column", () => {
    const labels = layoutGraph(tackle).captions.map((c) => c.label);
    expect(labels).toEqual(expect.arrayContaining(["Evidence", "Laws", "Inference", "Decision"]));
  });
});

describe("chainThrough", () => {
  it("returns the node, everything feeding it and everything it leads to", () => {
    expect([...chainThrough(tackle, "i2")].sort()).toEqual(["decision", "e1", "i2"]);
    expect(chainThrough(tackle, "e2").has("decision")).toBe(true);
    expect(chainThrough(tackle, "e2").has("e1")).toBe(false);
  });
});
