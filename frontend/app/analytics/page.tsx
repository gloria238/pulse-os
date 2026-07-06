"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import PageHeader from "@/components/page-header";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { AlertTriangle, CheckCircle2 } from "lucide-react";

export default function AnalyticsPage() {
  const [driftLog, setDriftLog] = useState<any[]>([]);
  const [summary, setSummary] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        const [log, s] = await Promise.all([api.getDriftLog(), api.getOutcomeSummary("30d")]);
        setDriftLog(Array.isArray(log) ? log : []);
        setSummary(s);
      } catch {
        // 后端可能未启动
      }
      setLoading(false);
    }
    load();
  }, []);

  return (
    <div>
      <PageHeader
        title="分析"
        description="模型漂移检测与进化闭环"
      />

      <div className="p-8">
        {loading ? (
          <div className="grid grid-cols-2 gap-6">
            <Card>
              <CardContent className="p-6">
                <Skeleton className="h-4 w-32 mb-3" />
                <Skeleton className="h-8 w-16" />
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-6">
                <Skeleton className="h-4 w-32 mb-3" />
                <Skeleton className="h-8 w-16" />
              </CardContent>
            </Card>
          </div>
        ) : (
          <>
            {/* Summary cards */}
            <div className="grid grid-cols-2 gap-6 mb-6">
              <Card>
                <CardHeader className="pb-2">
                  <CardDescription>正向信号率（近 30 天）</CardDescription>
                  <CardTitle className="text-3xl">
                    {summary ? `${Math.round((summary.positive_rate || 0) * 100)}%` : "—"}
                  </CardTitle>
                </CardHeader>
              </Card>
              <Card>
                <CardHeader className="pb-2">
                  <CardDescription>活跃漂移告警</CardDescription>
                  <CardTitle className="text-3xl flex items-center gap-2">
                    {summary?.active_drift_alerts || 0}
                    {summary?.active_drift_alerts > 0 ? (
                      <AlertTriangle className="w-5 h-5 text-red-500" />
                    ) : (
                      <CheckCircle2 className="w-5 h-5 text-emerald-500" />
                    )}
                  </CardTitle>
                </CardHeader>
              </Card>
            </div>

            {/* Drift log */}
            <Card>
              <CardHeader>
                <CardTitle className="text-base">漂移日志</CardTitle>
                <CardDescription>评估器漂移检测记录</CardDescription>
              </CardHeader>
              <CardContent>
                {driftLog.length === 0 ? (
                  <p className="text-sm text-zinc-400 py-8 text-center">
                    暂无漂移检测数据。系统每日 02:00 UTC 自动执行检测。
                  </p>
                ) : (
                  <div className="space-y-2">
                    {driftLog.slice(0, 10).map((d: any) => (
                      <div
                        key={d.id}
                        className="flex items-center justify-between py-2 border-b border-zinc-100 last:border-0"
                      >
                        <div>
                          <span className="text-sm font-medium text-zinc-900">{d.assessor_version}</span>
                          <span className="text-xs text-zinc-400 ml-2">{d.decision_type}</span>
                        </div>
                        <div className="flex items-center gap-3">
                          <span className="text-xs text-zinc-400">
                            {d.total_signals} 个信号，{d.human_override_count} 次被推翻
                          </span>
                          <Badge variant={d.is_alert ? "destructive" : "secondary"}>
                            漂移率 {(d.drift_rate * 100).toFixed(1)}%
                          </Badge>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </>
        )}
      </div>
    </div>
  );
}
