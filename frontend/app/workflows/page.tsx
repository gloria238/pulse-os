"use client";

import { useEffect, useState } from "react";

const API = "/api/pulse";
const DEFAULT_TENANT = "00000000-0000-0000-0000-000000000000";

interface WorkflowRun {
  id: string;
  workflow_type: string;
  processor_id: string;
  external_ref_id: string | null;
  status: string;
  started_at: string;
  ended_at: string | null;
  outcome: any;
}

export default function WorkflowsPage() {
  const [runs, setRuns] = useState<WorkflowRun[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      setLoading(true);
      const res = await fetch(`${API}/workflows?tenant_id=${DEFAULT_TENANT}`);
      const data = await res.json();
      setRuns(Array.isArray(data) ? data : []);
      setLoading(false);
    })();
  }, []);

  const statusColor = (s: string) => {
    const m: Record<string, string> = {
      running: "bg-blue-100 text-blue-700",
      completed: "bg-green-100 text-green-700",
      failed: "bg-red-100 text-red-700",
      abandoned: "bg-gray-100 text-gray-500",
    };
    return m[s] || "bg-gray-100";
  };

  return (
    <div>
      <h1 className="text-xl font-bold mb-4">Workflow Runs</h1>
      {loading ? (
        <p className="text-gray-500">Loading…</p>
      ) : runs.length === 0 ? (
        <p className="text-gray-500">No workflow runs yet.</p>
      ) : (
        <div className="grid gap-3">
          {runs.map((r) => (
            <div key={r.id} className="bg-white rounded-lg border p-4">
              <div className="flex items-center justify-between">
                <div>
                  <span className="font-semibold">{r.workflow_type}</span>
                  <span className="ml-2 text-xs text-gray-400">by {r.processor_id}</span>
                </div>
                <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${statusColor(r.status)}`}>
                  {r.status}
                </span>
              </div>
              <div className="text-xs text-gray-400 mt-1">
                Started: {new Date(r.started_at).toLocaleString()}
                {r.ended_at && ` · Ended: ${new Date(r.ended_at).toLocaleString()}`}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
