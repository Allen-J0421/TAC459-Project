import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  Background,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
  type ReactFlowInstance,
  type Viewport,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { BookOpen, Brain, Gavel, Maximize2, MousePointerClick, Play, ScanEye, ShieldCheck, ZoomIn, ZoomOut } from "lucide-react";
import { chainThrough, layoutGraph, type GraphLayout } from "../lib/graphLayout";
import { fmtTime } from "../lib/profile";
import type { Graph, GraphNode, Relation } from "../lib/types";

const EDGE_COLOR: Record<Relation, string> = {
  supports: "var(--ok)",
  contradicts: "var(--bad)",
  applies_to: "var(--primary)",
  leads_to: "var(--muted)",
};

const TYPE_LABEL = { evidence: "Evidence", rule: "Law", inference: "Inference", decision: "Decision" } as const;
const TYPE_ICON = { evidence: ScanEye, rule: BookOpen, inference: Brain, decision: Gavel } as const;

/** Viewport sizing: never grow past 1:1, never shrink text below MIN_ZOOM — scroll sideways instead. */
const PAD = 20;
const MIN_ZOOM = 0.8;

type Overlay = { addressed: Set<string>; missed: Set<string> } | null;
type RNodeData = { n: GraphNode; overlay: "addressed" | "missed" | null; dim: boolean; multiView: boolean };
type CaptionData = { label: string };

function RefNode({ data, selected }: NodeProps<Node<RNodeData>>) {
  const { n, overlay, dim, multiView } = data;
  const Icon = TYPE_ICON[n.type];
  return (
    <div className={`gnode ${n.type} ${overlay ?? ""} ${selected ? "sel" : ""} ${dim ? "dim" : ""}`} title={n.label}>
      <Handle type="target" position={Position.Left} />
      <div className="gnode-top">
        <span className="gtype"><Icon size={11} strokeWidth={2.5} aria-hidden />{TYPE_LABEL[n.type]}</span>
        {n.type === "evidence" && n.timestamp_s != null && <span className="ts">{fmtTime(n.timestamp_s)}{multiView && n.view != null ? ` · V${n.view + 1}` : ""}</span>}
        {n.type === "rule" && <span className="ts">{n.rule_id}{n.unverified ? " ?" : ""}</span>}
        {overlay === "addressed" && <span className="you">✓ you</span>}
        {overlay === "missed" && <span className="missed-tag">missed</span>}
      </div>
      <div className="gnode-label">{n.label}</div>
      <Handle type="source" position={Position.Right} />
    </div>
  );
}

function CaptionNode({ data }: NodeProps<Node<CaptionData>>) {
  return <div className="gcaption">{data.label}</div>;
}

const nodeTypes = { ref: RefNode, caption: CaptionNode };

/**
 * Fit the graph to a box `cw` px wide. The box grows to the graph's height, so only width can overflow; when it
 * does, the canvas is made as wide as the graph and the box scrolls sideways natively (so a vertical swipe over
 * the graph still scrolls the page on phones).
 */
function viewFor(L: GraphLayout, cw: number): { vp: Viewport; boxH: number; canvasW: number; overflow: boolean } {
  const availW = Math.max(cw - 2 * PAD, 1);
  const zoom = Math.max(MIN_ZOOM, Math.min(1, availW / L.width));
  const w = L.width * zoom;
  const overflow = w > availW + 1;
  return {
    vp: { x: overflow ? PAD : (cw - w) / 2, y: PAD, zoom },
    boxH: L.height * zoom + 2 * PAD,
    canvasW: overflow ? w + 2 * PAD : cw,
    overflow,
  };
}

interface Props {
  graph: Graph;
  overlay?: Overlay;
  ruleSnippets?: Record<string, { title: string; text: string | null }>;
  onSeek?: (seconds: number, view: number | null) => void;
  /** Number of camera views in the case; evidence shows which view it came from when there is more than one. */
  views?: number;
}

export default function ReasoningGraph({ graph, overlay = null, ruleSnippets = {}, onSeek, views = 1 }: Props) {
  const [selected, setSelected] = useState<GraphNode | null>(null);
  const [cw, setCw] = useState(0);
  const [moved, setMoved] = useState(false); // user zoomed: allow dragging the canvas even on touch screens
  const flow = useRef<ReactFlowInstance<Node, Edge> | null>(null);
  const box = useRef<HTMLDivElement>(null);

  const L = useMemo(() => layoutGraph(graph), [graph]);
  const view = useMemo(() => viewFor(L, cw), [L, cw]);

  // track the container width; the layout is fixed, so the viewport follows from it
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    setCw(el.clientWidth);
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(() => setCw(el.clientWidth));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useLayoutEffect(() => {
    if (cw && !moved) flow.current?.setViewport(view.vp);
  }, [view, cw, moved]);

  const chain = useMemo(() => (selected ? chainThrough(graph, selected.id) : null), [graph, selected]);

  const { nodes, edges } = useMemo(() => {
    const nodes: Node[] = [
      ...L.captions.map((c) => ({
        id: c.id, type: "caption", position: { x: c.x, y: c.y }, data: { label: c.label },
        draggable: false, selectable: false, connectable: false, focusable: false,
      })),
      ...graph.nodes.map((n) => ({
        id: n.id,
        type: "ref",
        position: L.pos[n.id],
        data: {
          n,
          dim: !!chain && !chain.has(n.id),
          multiView: views > 1,
          overlay: overlay?.addressed.has(n.id) ? "addressed" : overlay?.missed.has(n.id) ? "missed" : null,
        } satisfies RNodeData,
        selected: selected?.id === n.id,
        draggable: false,
        connectable: false,
      })),
    ];
    const edges: Edge[] = graph.edges.map((e) => {
      const off = !!chain && !(chain.has(e.source) && chain.has(e.target));
      return {
        id: `${e.source}-${e.target}`,
        source: e.source,
        target: e.target,
        focusable: false,
        style: {
          stroke: EDGE_COLOR[e.relation],
          strokeWidth: chain && !off ? 2.6 : e.relation === "leads_to" ? 1.6 : 2,
          strokeDasharray: e.relation === "contradicts" ? "5 4" : undefined,
          opacity: off ? 0.12 : 1,
          transition: "opacity 0.15s",
        },
        markerEnd: { type: MarkerType.ArrowClosed, color: EDGE_COLOR[e.relation] },
        ariaLabel: `${e.source} ${e.relation} ${e.target}`,
      };
    });
    return { nodes, edges };
  }, [graph, L, overlay, chain, selected, views]);

  const snippet = selected?.rule_id ? ruleSnippets[selected.rule_id] : undefined;
  const zoom = (dir: 1 | -1) => {
    setMoved(true);
    if (dir > 0) flow.current?.zoomIn({ duration: 150 });
    else flow.current?.zoomOut({ duration: 150 });
  };
  const reset = () => {
    setMoved(false);
    flow.current?.setViewport(view.vp, { duration: 200 });
  };

  return (
    <section className="card graph-card" aria-labelledby="graph-h">
      <header className="card-head">
        <div>
          <h2 id="graph-h">Reasoning graph</h2>
          <p className="muted small">How RefAI got from what it saw to its call. Read left to right.</p>
        </div>
        <div className="graph-tools">
          <div className="legend">
            <span><i className="sw ok" />supports</span>
            <span><i className="sw bad dashed" />contradicts</span>
            <span><i className="sw primary" />Law applies</span>
            {overlay && (
              <>
                <span><i className="sw box addressed" />you covered</span>
                <span><i className="sw box missed" />you missed</span>
              </>
            )}
          </div>
          <div className="zoom-btns" role="group" aria-label="Graph zoom">
            <button className="icon-btn" onClick={() => zoom(-1)} aria-label="Zoom out" title="Zoom out"><ZoomOut size={16} /></button>
            <button className="icon-btn" onClick={() => zoom(1)} aria-label="Zoom in" title="Zoom in"><ZoomIn size={16} /></button>
            <button className="icon-btn" onClick={reset} aria-label="Reset view" title="Reset view"><Maximize2 size={15} /></button>
          </div>
        </div>
      </header>

      <div className="graph-body">
        <div>
          <div className={`graph-box ${moved ? "pannable" : "static"}`} ref={box} style={{ height: view.boxH }}>
            <div className="graph-canvas" style={{ width: view.canvasW || "100%" }}>
              <ReactFlow
                nodes={nodes}
                edges={edges}
                nodeTypes={nodeTypes}
                onInit={(inst) => {
                  flow.current = inst as unknown as ReactFlowInstance<Node, Edge>;
                  if (box.current) inst.setViewport(viewFor(L, box.current.clientWidth).vp);
                }}
                proOptions={{ hideAttribution: true }}
                minZoom={0.4}
                maxZoom={1.6}
                nodesDraggable={false}
                nodesConnectable={false}
                elementsSelectable
                panOnDrag={moved}
                zoomOnPinch={moved}
                zoomOnScroll={false}
                zoomOnDoubleClick={false}
                preventScrolling={false}
                onNodeClick={(_, node) => {
                  if (node.type !== "ref") return;
                  const n = (node.data as RNodeData).n;
                  setSelected((s) => (s?.id === n.id ? null : n));
                  if (n.type === "evidence" && n.timestamp_s != null) onSeek?.(n.timestamp_s, n.view);
                }}
                onPaneClick={() => setSelected(null)}
              >
                <Background gap={18} size={1.2} />
              </ReactFlow>
            </div>
          </div>
          {view.overflow && !moved && <p className="pan-hint">Scroll sideways to see the whole graph →</p>}
        </div>

        <aside className="graph-side" aria-live="polite">
          {selected ? (
            <div className={`node-detail ${selected.type}`}>
              <div className="nd-head">
                <span className="gtype">{(() => { const I = TYPE_ICON[selected.type]; return <I size={12} strokeWidth={2.5} aria-hidden />; })()}{TYPE_LABEL[selected.type]}</span>
                <span className="nd-conf">{Math.round(selected.confidence * 100)}% confidence</span>
              </div>
              <strong className="nd-title">{selected.label}</strong>
              <p>{selected.detail}</p>
              {selected.type === "evidence" && selected.timestamp_s != null && onSeek && (
                <button className="btn small" onClick={() => onSeek(selected.timestamp_s!, selected.view)}>
                  <Play size={14} aria-hidden /> Jump to {fmtTime(selected.timestamp_s)}{views > 1 && selected.view != null ? ` (view ${selected.view + 1})` : ""}
                </button>
              )}
              {selected.type === "rule" && selected.rule_id && (
                <div className="rule-quote">
                  <strong>{snippet?.title ?? selected.rule_id}</strong>
                  {snippet?.text ? <p>{snippet.text}</p> : <p className="muted">Rule text not loaded — unverified citation.</p>}
                  <Link to={`/rules?law=${selected.rule_id.split(".")[0]}#${selected.rule_id}`}>Open in Rules Library →</Link>
                </div>
              )}
              <button className="link small nd-clear" onClick={() => setSelected(null)}>Show the whole graph</button>
            </div>
          ) : (
            <div className="graph-guide">
              <p className="guide-title"><MousePointerClick size={15} aria-hidden /> How to read it</p>
              <ol>
                <li><span className="gtype evidence"><ScanEye size={11} aria-hidden />Evidence</span> what RefAI saw in the clip{onSeek ? " — click to jump the video there" : ""}</li>
                <li><span className="gtype rule"><BookOpen size={11} aria-hidden />Laws</span> the IFAB Laws it applied</li>
                <li><span className="gtype inference"><Brain size={11} aria-hidden />Inference</span> what it concluded from them</li>
                <li><span className="gtype decision-key"><Gavel size={11} aria-hidden />Decision</span> the recommended call</li>
              </ol>
              <p className="muted small">Select any box to read it in full and highlight its line of reasoning.</p>
            </div>
          )}

          {(graph.warnings.length > 0 || graph.fallback) && (
            <details className="guardrails">
              <summary><ShieldCheck size={14} aria-hidden /> Guardrail notes ({graph.warnings.length})</summary>
              <ul>{graph.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>
            </details>
          )}
        </aside>
      </div>
    </section>
  );
}
