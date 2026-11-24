import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
  type ReactFlowInstance,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { BookOpen, Brain, Gavel, Play, ScanEye, ShieldCheck } from "lucide-react";
import { fmtTime } from "../lib/profile";
import type { Graph, GraphNode, Relation } from "../lib/types";

// horizontal (wide card): columns = layers, left → right
const COL_W = 290;
const ROW_H = 96;
// vertical (side panel): layers stacked top → bottom, two columns per layer
const V_COL_W = 186;
const V_ROW_H = 84;
const V_GAP = 44;

const EDGE_COLOR: Record<Relation, string> = {
  supports: "var(--ok)",
  contradicts: "var(--bad)",
  applies_to: "var(--primary)",
  leads_to: "var(--muted)",
};

const TYPE_LABEL = { evidence: "Evidence", rule: "Rule", inference: "Inference", decision: "Decision" } as const;
const TYPE_ICON = { evidence: ScanEye, rule: BookOpen, inference: Brain, decision: Gavel } as const;

type Overlay = { addressed: Set<string>; missed: Set<string> } | null;
type RNodeData = { n: GraphNode; overlay: "addressed" | "missed" | null; vertical: boolean };

function RefNode({ data, selected }: NodeProps<Node<RNodeData>>) {
  const { n, overlay, vertical } = data;
  const Icon = TYPE_ICON[n.type];
  return (
    <div className={`gnode ${n.type} ${overlay ?? ""} ${selected ? "sel" : ""} ${vertical ? "compact" : ""}`} title={vertical ? n.label : undefined}>
      <Handle type="target" position={vertical ? Position.Top : Position.Left} />
      <div className="gnode-top">
        <span className="gtype"><Icon size={11} strokeWidth={2.5} aria-hidden />{TYPE_LABEL[n.type]}</span>
        {n.type === "evidence" && n.timestamp_s != null && <span className="ts">{fmtTime(n.timestamp_s)}</span>}
        {n.type === "rule" && <span className="ts">{n.rule_id}{n.unverified ? " ?" : ""}</span>}
        {overlay === "addressed" && <span className="you">✓ you</span>}
        {overlay === "missed" && <span className="missed-tag">missed</span>}
      </div>
      <div className="gnode-label">{n.label}</div>
      <Handle type="source" position={vertical ? Position.Bottom : Position.Right} />
    </div>
  );
}

const nodeTypes = { ref: RefNode };

/** Positions for the side-panel layout: evidence | rules side by side, then inferences in pairs, decision last. */
function verticalPositions(nodes: GraphNode[]): Record<string, { x: number; y: number }> {
  const pos: Record<string, { x: number; y: number }> = {};
  const layers = [...new Set(nodes.map((n) => n.layer))].sort((a, b) => a - b);
  let y = 0;
  for (const layer of layers) {
    const inLayer = nodes.filter((n) => n.layer === layer).sort((a, b) => a.order - b.order);
    const evidence = inLayer.filter((n) => n.type === "evidence");
    const rules = inLayer.filter((n) => n.type === "rule");
    if (evidence.length && rules.length && evidence.length + rules.length === inLayer.length) {
      evidence.forEach((n, i) => (pos[n.id] = { x: 0, y: y + i * V_ROW_H }));
      rules.forEach((n, i) => (pos[n.id] = { x: V_COL_W, y: y + i * V_ROW_H }));
      y += Math.max(evidence.length, rules.length) * V_ROW_H;
    } else {
      inLayer.forEach((n, i) => {
        const row = Math.floor(i / 2);
        const alone = i === inLayer.length - 1 && inLayer.length % 2 === 1;
        pos[n.id] = { x: alone ? V_COL_W / 2 : (i % 2) * V_COL_W, y: y + row * V_ROW_H };
      });
      y += Math.ceil(inLayer.length / 2) * V_ROW_H;
    }
    y += V_GAP;
  }
  return pos;
}

interface Props {
  graph: Graph;
  overlay?: Overlay;
  ruleSnippets?: Record<string, { title: string; text: string | null }>;
  onSeek?: (seconds: number, view: number | null) => void;
  /** Compact top-to-bottom layout that fills its container (side panel). */
  vertical?: boolean;
}

export default function ReasoningGraph({ graph, overlay = null, ruleSnippets = {}, onSeek, vertical = false }: Props) {
  const [selected, setSelected] = useState<GraphNode | null>(null);
  const flow = useRef<ReactFlowInstance<Node<RNodeData>, Edge> | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const padding = vertical ? 0.08 : 0.12;

  // keep the whole graph in view when the panel is resized
  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    let t: ReturnType<typeof setTimeout>;
    const ro = new ResizeObserver(() => {
      clearTimeout(t);
      t = setTimeout(() => flow.current?.fitView({ padding }), 60);
    });
    ro.observe(el);
    return () => {
      clearTimeout(t);
      ro.disconnect();
    };
  }, [padding]);

  const { nodes, edges } = useMemo(() => {
    const perCol: Record<number, number> = {};
    graph.nodes.forEach((n) => (perCol[n.layer] = (perCol[n.layer] ?? 0) + 1));
    const vpos = vertical ? verticalPositions(graph.nodes) : null;
    const nodes: Node<RNodeData>[] = graph.nodes.map((n) => ({
      id: n.id,
      type: "ref",
      position: vpos ? vpos[n.id] : { x: n.layer * COL_W, y: (n.order - (perCol[n.layer] - 1) / 2) * ROW_H },
      data: {
        n,
        vertical,
        overlay: overlay?.addressed.has(n.id) ? "addressed" : overlay?.missed.has(n.id) ? "missed" : null,
      },
      draggable: false,
      connectable: false,
    }));
    const edges: Edge[] = graph.edges.map((e) => ({
      id: `${e.source}-${e.target}`,
      source: e.source,
      target: e.target,
      animated: false,
      style: {
        stroke: EDGE_COLOR[e.relation],
        strokeWidth: e.relation === "leads_to" ? 1.6 : 2,
        strokeDasharray: e.relation === "contradicts" ? "5 4" : undefined,
      },
      markerEnd: { type: MarkerType.ArrowClosed, color: EDGE_COLOR[e.relation] },
      ariaLabel: `${e.source} ${e.relation} ${e.target}`,
    }));
    return { nodes, edges };
  }, [graph, overlay, vertical]);

  const snippet = selected?.rule_id ? ruleSnippets[selected.rule_id] : undefined;

  const legend = (
    <div className="legend">
      <span><i className="sw ok" />supports</span>
      <span><i className="sw bad dashed" />contradicts</span>
      <span><i className="sw primary" />rule applies</span>
      {overlay && (
        <>
          <span><i className="sw box addressed" />you covered</span>
          <span><i className="sw box missed" />you missed</span>
        </>
      )}
    </div>
  );

  return (
    <section className={`card graph-card ${vertical ? "fill" : ""}`} aria-labelledby="graph-h">
      {vertical ? (
        <header className="graph-head">
          <h2 id="graph-h" title="Evidence and rules feed into inferences and the final decision. Select a node for details.">Reasoning graph</h2>
          {legend}
        </header>
      ) : (
        <header className="card-head">
          <div>
            <h2 id="graph-h">Reasoning graph</h2>
            <p className="muted small">
              Evidence and rules feed into inferences and the final decision. Select a node for details
              {onSeek ? "; evidence nodes jump the clip to that moment" : ""}.
            </p>
          </div>
          {legend}
        </header>
      )}
      <div className="graph-box" ref={box}>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          fitView
          fitViewOptions={{ padding }}
          onInit={(inst) => (flow.current = inst)}
          proOptions={{ hideAttribution: true }}
          minZoom={0.3}
          maxZoom={1.6}
          nodesDraggable={false}
          nodesConnectable={false}
          elementsSelectable
          onNodeClick={(_, node) => {
            const n = (node.data as RNodeData).n;
            setSelected(n);
            if (n.type === "evidence" && n.timestamp_s != null) onSeek?.(n.timestamp_s, n.view);
          }}
          onPaneClick={() => setSelected(null)}
        >
          <Background gap={18} size={1.2} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>

      <div className="graph-foot">
        {selected ? (
          <div className={`node-detail ${selected.type}`} aria-live="polite">
            <div className="nd-head">
              <span className="gtype">{(() => { const I = TYPE_ICON[selected.type]; return <I size={12} strokeWidth={2.5} aria-hidden />; })()}{TYPE_LABEL[selected.type]}</span>
              <strong>{selected.label}</strong>
              <span className="nd-conf">{Math.round(selected.confidence * 100)}% confidence</span>
            </div>
            <p>{selected.detail}</p>
            {selected.type === "evidence" && selected.timestamp_s != null && onSeek && (
              <button className="btn small" onClick={() => onSeek(selected.timestamp_s!, selected.view)}>
                <Play size={14} aria-hidden /> Jump to {fmtTime(selected.timestamp_s)}{selected.view ? ` (view ${selected.view})` : ""}
              </button>
            )}
            {selected.type === "rule" && selected.rule_id && (
              <div className="rule-quote">
                <strong>{snippet?.title ?? selected.rule_id}</strong>
                {snippet?.text ? <p>{snippet.text}</p> : <p className="muted">Rule text not loaded — unverified citation.</p>}
                <Link to={`/rules?law=${selected.rule_id.split(".")[0]}#${selected.rule_id}`}>Open in Rules Library →</Link>
              </div>
            )}
          </div>
        ) : (
          <p className="nd-empty">Select a node to see its full reasoning{vertical && onSeek ? "; evidence jumps the clip" : ""}.</p>
        )}

        {(graph.warnings.length > 0 || graph.fallback) && (
          <details className="guardrails">
            <summary><ShieldCheck size={14} aria-hidden /> Guardrail notes ({graph.warnings.length})</summary>
            <ul>{graph.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>
          </details>
        )}
      </div>
    </section>
  );
}
