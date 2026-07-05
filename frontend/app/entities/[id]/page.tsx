"use client";

import { useEffect, useState, useCallback } from "react";
import { useParams } from "next/navigation";

const API = "/api/pulse";
const DEFAULT_TENANT = "00000000-0000-0000-0000-000000000000";

interface TimelineEntry {
  date: string;
  event_type: string;
  description: string;
}

interface ContextData {
  status: string;
  context: {
    id: string;
    summary: string;
    timeline: TimelineEntry[];
    key_entities: string[];
    version: number;
    generated_at: string;
    status: string;
  } | null;
  eta_seconds: number | null;
}

export default function EntityDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [entity, setEntity] = useState<any>(null);
  const [context, setContext] = useState<ContextData | null>(null);
  const [polling, setPolling] = useState(false);
  const [loading, setLoading] = useState(true);

  const fetchContext = useCallback(async () => {
    if (!id) return;
    const res = await fetch(`${API}/contexts/${id}?tenant_id=${DEFAULT_TENANT}`);
    const data = await res.json();
    setContext(data);
    if (data.status === "building" || data.status === "rebuilding") {
      setPolling(true);
    } else {
      setPolling(false);
    }
  }, [id]);

  useEffect(() => {
    if (!id) return;
    (async () => {
      setLoading(true);
      const [entRes] = await Promise.all([
        fetch(`${API}/entities/${id}?tenant_id=${DEFAULT_TENANT}`),
        fetchContext(),
      ]);
      const entData = await entRes.json();
      setEntity(entData);
      setLoading(false);
    })();
  }, [id, fetchContext]);

  // Poll every 5s when building/rebuilding
  useEffect(() => {
    if (!polling) return;
    const interval = setInterval(fetchContext, 5000);
    return () => clearInterval(interval);
  }, [polling, fetchContext]);

  const handleRebuild = async () => {
    await fetch(`${API}/contexts/${id}/rebuild?tenant_id=${DEFAULT_TENANT}`, { method: "POST" });
    setPolling(true);
    fetchContext();
  };

  const submitOutcome = async (signal: "positive" | "negative" | "neutral") => {
    if (!context?.context?.id) return;
    await fetch(`${API}/outcomes`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        context_id: context.context.id,
        context_version: context.context.version,
        decision_type: "context.review",
        outcome_signal: signal,
        signal_source: "human",
        tenant_id: DEFAULT_TENANT,
      }),
    });
    alert(`Outcome "${signal}" submitted.`);
  };

  if (loading) return <p className="text-gray-500">Loading…</p>;
  if (!entity || entity.detail) return <p className="text-red-500">Entity not found.</p>;

  return (
    <div>
      {/* Entity header */}
      <div className="bg-white rounded-lg border p-6 mb-4">
        <h1 className="text-2xl font-bold">{entity.name}</h1>
        <div className="flex gap-2 mt-2 text-sm text-gray-500">
          <span className="bg-gray-100 px-2 py-0.5 rounded">{entity.type}</span>
          {entity.aliases?.map((a: string) => (
            <span key={a} className="bg-gray-100 px-2 py-0.5 rounded">{a}</span>
          ))}
        </div>
      </div>

      {/* Context section */}
      <div className="bg-white rounded-lg border p-6 mb-4">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-lg font-semibold">
            Context{" "}
            {context?.status && (
              <span className={`ml-2 text-xs px-2 py-0.5 rounded-full font-medium ${
                context.status === "fresh" ? "bg-green-100 text-green-700" :
                context.status === "stale" ? "bg-yellow-100 text-yellow-700" :
                "bg-blue-100 text-blue-700"
              }`}>
                {context.status}
              </span>
            )}
          </h2>
          <button
            onClick={handleRebuild}
            className="text-sm bg-blue-600 text-white px-3 py-1.5 rounded hover:bg-blue-700"
          >
            Rebuild Context
          </button>
        </div>

        {context?.status === "building" ? (
          <p className="text-gray-500">
            Building context… (ETA: {context.eta_seconds || 30}s)
          </p>
        ) : context?.status === "rebuilding" ? (
          <p className="text-gray-500">Rebuilding in progress…</p>
        ) : context?.context?.summary ? (
          <div>
            <p className="text-gray-700 whitespace-pre-wrap">{context.context.summary}</p>

            {/* Timeline */}
            {context.context.timeline?.length > 0 && (
              <div className="mt-4">
                <h3 className="text-sm font-semibold text-gray-500 mb-2">Timeline</h3>
                <div className="space-y-2">
                  {context.context.timeline.slice(0, 10).map((t: TimelineEntry, i: number) => (
                    <div key={i} className="flex gap-3 text-sm border-l-2 border-blue-200 pl-3">
                      <span className="text-gray-400 w-24 shrink-0">{t.date?.slice(0, 10)}</span>
                      <span className="text-gray-500 font-mono text-xs w-32 shrink-0">{t.event_type}</span>
                      <span>{t.description}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Key entities */}
            {context.context.key_entities?.length > 0 && (
              <div className="mt-4">
                <h3 className="text-sm font-semibold text-gray-500 mb-1">Key Entities</h3>
                <div className="flex gap-2 flex-wrap">
                  {context.context.key_entities.map((ke: any, i: number) => (
                    <span key={i} className="text-xs bg-gray-100 px-2 py-0.5 rounded">
                      {typeof ke === "string" ? ke : ke.name || JSON.stringify(ke)}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Outcome Signal buttons */}
            <div className="flex gap-2 mt-6 pt-4 border-t">
              <button
                onClick={() => submitOutcome("positive")}
                className="text-sm bg-green-600 text-white px-3 py-1.5 rounded hover:bg-green-700"
              >
                ✓ Accurate
              </button>
              <button
                onClick={() => submitOutcome("negative")}
                className="text-sm bg-red-600 text-white px-3 py-1.5 rounded hover:bg-red-700"
              >
                ✗ Inaccurate
              </button>
              <button
                onClick={() => submitOutcome("neutral")}
                className="text-sm bg-gray-500 text-white px-3 py-1.5 rounded hover:bg-gray-600"
              >
                ⟳ Outdated
              </button>
            </div>
          </div>
        ) : (
          <p className="text-gray-500">No context data yet. Push events to generate context.</p>
        )}
      </div>
    </div>
  );
}
