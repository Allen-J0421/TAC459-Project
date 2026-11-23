import { useMemo, useState } from "react";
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
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { BookOpen, Brain, Gavel, Play, ScanEye, ShieldCheck } from "lucide-react";
import { fmtTime } from "../lib/profile";
import type { Graph, GraphNode, Relation } from "../lib/types";

const COL_W = 290;
const ROW_H = 96;

const EDGE_COLOR: Record<Relation, string> = {
  supports: "var(--ok)",
  contradicts: "var(--bad)",
  applies_to: "var(--primary)",
  leads_to: "var(--muted)",
};

const TYPE_LABEL = { evidence: "Evidence", rule: "Rule", inference: "Inference", decision: "Decision" } as const;
const TYPE_ICON = { evidence: ScanEye, rule: BookOpen, inference: Brain, decision: Gavel } as const;

type Overlay = { addressed: Set<string>; missed: Set<string> } | null;
type RNodeData = { n: GraphNode; overlay: "addressed" | "missed" | null };

function RefNode({ data, selected }: NodeProps<Node<RNodeData>>) {
  const { n, overlay } = data;
  const Icon = TYPE_ICON[n.type];
  return (
    <div className={`gnode ${n.type} ${overlay ?? ""} ${selected ? "sel" : ""}`}>
      <Handle type="target" position={Position.Left} />
      <div className="gnode-top">
        <span className="gtype"><Icon size={11} strokeWidth={2.5} aria-hidden />{TYPE_LABEL[n.type]}</span>
        {n.type === "evidence" && n.timestamp_s != null && <span className="ts">{fmtTime(n.timestamp_s)}</span>}
        {n.type === "rule" && <span className="ts">{n.rule_id}{n.unverified ? " ?" : ""}</span>}
        {overlay === "addressed" && <span className="you">✓ you</span>}
        {overlay === "missed" && <span className="missed-tag">missed</span>}
      </div>
      <div className="gnode-label">{n.label}</div>
      <Handle type="source" position={Position.Right} />
    </div>
  );
}

const nodeTypes = { ref: RefNode };

interface Props {
  graph: Graph;
  overlay?: Overlay;
  ruleSnippets?: Record<string, { title: string; text: string | null }>;
  onSeek?: (seconds: number, view: number | null) => void;
}

export default function ReasoningGraph({ graph, overlay = null, ruleSnippets = {}, onSeek }: Props) {
  const [selected, setSelected] = useState<GraphNode | null>(null);

  const { nodes, edges } = useMemo(() => {
    const perCol: Record<number, number> = {};
    graph.nodes.forEach((n) => (perCol[n.layer] = (perCol[n.layer] ?? 0) + 1));
    const nodes: Node<RNodeData>[] = graph.nodes.map((n) => ({
      id: n.id,
      type: "ref",
      position: { x: n.layer * COL_W, y: (n.order - (perCol[n.layer] - 1) / 2) * ROW_H },
      data: {
        n,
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
  }, [graph, overlay]);

  const snippet = selected?.rule_id ? ruleSnippets[selected.rule_id] : undefined;

  return (
    <section className="card graph-card" aria-labelledby="graph-h">
      <header className="card-head">
        <div>
          <h2 id="graph-h">Reasoning graph</h2>
          <p className="muted small">
            Evidence and rules feed into inferences and the final decision. Select a node for details
            {onSeek ? "; evidence nodes jump the clip to that moment" : ""}.
          </p>
        </div>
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
      </header>
      <div className="graph-box">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          fitView
          fitViewOptions={{ padding: 0.12 }}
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
          <Background gap={18} size={1.2} color="#d5dbe7" />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>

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
        <p className="nd-empty">Select a node to see its full reasoning.</p>
      )}

      {(graph.warnings.length > 0 || graph.fallback) && (
        <details className="guardrails">
          <summary><ShieldCheck size={14} aria-hidden /> Guardrail notes ({graph.warnings.length})</summary>
          <ul>{graph.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>
        </details>
      )}
    </section>
  );
}
