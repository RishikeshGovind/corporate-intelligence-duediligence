"use client";

import {
  Background,
  Controls,
  Edge,
  MarkerType,
  MiniMap,
  Node,
  ReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Building2, GitBranch, Shield, User } from "lucide-react";
import { useMemo } from "react";

interface GraphNodeData {
  id: string;
  label: string;
  kind: string;
  is_root?: boolean;
}

interface GraphEdgeData {
  source: string;
  target: string;
  share_min?: number | null;
  share_max?: number | null;
  interest_kinds?: string[];
}

function computeLayeredPositions(
  rawNodes: GraphNodeData[],
  rawEdges: GraphEdgeData[]
): Map<string, { x: number; y: number }> {
  const positions = new Map<string, { x: number; y: number }>();
  if (rawNodes.length === 0) return positions;

  // Build reverse adjacency (target -> sources) so owners sit above the subject company
  const parentsOf = new Map<string, string[]>();
  for (const e of rawEdges) {
    const list = parentsOf.get(e.target) || [];
    list.push(e.source);
    parentsOf.set(e.target, list);
  }

  const root = rawNodes.find((n) => n.is_root) || rawNodes[0];
  const depthMap = new Map<string, number>();
  const queue: Array<{ id: string; depth: number }> = [{ id: root.id, depth: 0 }];
  depthMap.set(root.id, 0);

  while (queue.length > 0) {
    const cur = queue.shift()!;
    for (const parentId of parentsOf.get(cur.id) || []) {
      if (!depthMap.has(parentId)) {
        depthMap.set(parentId, cur.depth + 1);
        queue.push({ id: parentId, depth: cur.depth + 1 });
      }
    }
  }

  // Assign any remaining nodes (e.g. subsidiaries or disconnected) to depth -1 or maxDepth + 1
  const maxDepth = Math.max(0, ...Array.from(depthMap.values()));
  for (const n of rawNodes) {
    if (!depthMap.has(n.id)) {
      depthMap.set(n.id, maxDepth + 1);
    }
  }

  // Group by layer (higher depth = higher on screen, so invert Y)
  const layers = new Map<number, GraphNodeData[]>();
  for (const n of rawNodes) {
    const d = depthMap.get(n.id) ?? 0;
    const arr = layers.get(d) || [];
    arr.push(n);
    layers.set(d, arr);
  }

  const layerKeys = Array.from(layers.keys()).sort((a, b) => b - a);
  const xSpacing = 270;
  const ySpacing = 140;

  layerKeys.forEach((d, rowIdx) => {
    const rowNodes = layers.get(d) || [];
    const totalWidth = (rowNodes.length - 1) * xSpacing;
    rowNodes.forEach((n, colIdx) => {
      positions.set(n.id, {
        x: colIdx * xSpacing - totalWidth / 2,
        y: rowIdx * ySpacing,
      });
    });
  });

  return positions;
}

export function OwnershipGraph({
  rawNodes,
  rawEdges,
}: {
  rawNodes: GraphNodeData[];
  rawEdges: GraphEdgeData[];
}) {
  const { nodes, edges } = useMemo(() => {
    const posMap = computeLayeredPositions(rawNodes, rawEdges);

    const builtNodes: Node[] = rawNodes.map((n) => {
      const pos = posMap.get(n.id) || { x: 0, y: 0 };
      const isPerson = n.kind === "person";
      const isRoot = Boolean(n.is_root);

      return {
        id: n.id,
        position: pos,
        data: {
          label: (
            <div className="flex items-center gap-2 text-left">
              <div
                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-md ${
                  isRoot
                    ? "bg-slate-900 text-white"
                    : isPerson
                    ? "bg-blue-100 text-blue-700"
                    : "bg-slate-100 text-slate-700"
                }`}
              >
                {isRoot ? (
                  <Shield className="h-3.5 w-3.5" />
                ) : isPerson ? (
                  <User className="h-3.5 w-3.5" />
                ) : (
                  <Building2 className="h-3.5 w-3.5" />
                )}
              </div>
              <div className="min-w-0">
                <p className="truncate font-semibold text-slate-900 text-xs">{n.label}</p>
                <p className="text-[10px] uppercase tracking-wide text-slate-500">
                  {isRoot ? "Subject Company" : n.kind}
                </p>
              </div>
            </div>
          ),
        },
        style: {
          width: 220,
          padding: "8px 10px",
          borderRadius: 10,
          border: isRoot
            ? "2px solid #0f172a"
            : isPerson
            ? "1.5px solid #93c5fd"
            : "1px solid #cbd5e1",
          background: isRoot ? "#f8fafc" : isPerson ? "#eff6ff" : "#ffffff",
          boxShadow: "0 1px 3px 0 rgb(0 0 0 / 0.06)",
        },
      };
    });

    const builtEdges: Edge[] = rawEdges.map((e, idx) => ({
      id: `e-${idx}`,
      source: e.source,
      target: e.target,
      label:
        e.share_min != null && e.share_max != null
          ? `${e.share_min}–${e.share_max}%`
          : (e.interest_kinds || []).join(", "),
      labelStyle: { fontSize: 10, fill: "#334155", fontWeight: 600 },
      labelBgStyle: { fill: "#ffffff", fillOpacity: 0.9 },
      style: { stroke: "#64748b", strokeWidth: 1.5 },
      markerEnd: { type: MarkerType.ArrowClosed, color: "#64748b" },
      animated: true,
    }));

    return { nodes: builtNodes, edges: builtEdges };
  }, [rawNodes, rawEdges]);

  if (rawNodes.length === 0) {
    return (
      <div className="flex h-72 flex-col items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50/50 text-center p-6">
        <GitBranch className="h-8 w-8 text-slate-400 mb-2" />
        <p className="text-sm font-medium text-slate-700">No ownership nodes mapped</p>
        <p className="text-xs text-slate-500 mt-1 max-w-md">
          This company may be exempt from the PSC register (e.g., publicly listed) or have no registered persons with significant control.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap items-center gap-4 text-xs text-slate-600">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-3 w-3 rounded border-2 border-slate-900 bg-slate-50" />
          Subject Company
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-3 w-3 rounded border border-blue-300 bg-blue-50" />
          Person (PSC)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-3 w-3 rounded border border-slate-300 bg-white" />
          Corporate Entity
        </span>
      </div>
      <div className="h-[420px] w-full rounded-xl border border-slate-200 bg-slate-50/30 overflow-hidden">
        <ReactFlow nodes={nodes} edges={edges} fitView fitViewOptions={{ padding: 0.25 }}>
          <Background color="#e2e8f0" gap={16} />
          <Controls />
          <MiniMap
            nodeColor={(n) =>
              n.style?.background ? String(n.style.background) : "#ffffff"
            }
            maskColor="rgb(248, 250, 252, 0.7)"
          />
        </ReactFlow>
      </div>
    </div>
  );
}
