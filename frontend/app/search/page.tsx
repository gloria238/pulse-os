"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import PageHeader from "@/components/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { SearchIcon, Loader2 } from "lucide-react";

interface SearchResult {
  event_id: string;
  score: number;
  type: string;
  domain: string;
  occurred_at: string;
  payload_summary: string;
}

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);

  async function handleSearch() {
    if (!query.trim()) return;
    setLoading(true);
    setSearched(true);
    try {
      const data = await api.semanticSearch(query);
      setResults(data.results || []);
    } catch {
      setResults([]);
    }
    setLoading(false);
  }

  return (
    <div>
      <PageHeader title="语义搜索" description="基于向量相似度检索相关事件" />

      <div className="p-8">
        {/* Search bar */}
        <div className="flex gap-2 mb-6">
          <div className="relative flex-1">
            <SearchIcon className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-zinc-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleSearch()}
              placeholder='搜索事件，例如"销售跟进"、"PR 合并"…'
              className="w-full pl-9 pr-4 py-2 rounded-md border border-zinc-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-zinc-200 focus:border-zinc-300"
            />
          </div>
          <Button onClick={handleSearch} disabled={loading}>
            {loading ? <Loader2 className="w-4 h-4 animate-spin mr-1" /> : null}
            搜索
          </Button>
        </div>

        {/* Results */}
        {!searched ? (
          <Card>
            <CardContent className="p-12 text-center">
              <SearchIcon className="w-8 h-8 text-zinc-300 mx-auto mb-3" />
              <p className="text-zinc-500">输入关键词，用自然语言搜索相关事件。</p>
              <p className="text-sm text-zinc-400 mt-1">
                结果按向量相似度排序，租户数据完全隔离。
              </p>
            </CardContent>
          </Card>
        ) : loading ? (
          <div className="text-center py-12 text-zinc-400">
            <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2" />
            搜索中…
          </div>
        ) : results.length === 0 ? (
          <Card>
            <CardContent className="p-12 text-center">
              <p className="text-zinc-500">未找到结果。</p>
              <p className="text-sm text-zinc-400 mt-1">尝试其他关键词。</p>
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-3">
            {results.map((r) => (
              <Card key={r.event_id}>
                <CardContent className="p-4">
                  <div className="flex items-start justify-between mb-1">
                    <span className="font-medium text-zinc-900 text-sm">{r.type}</span>
                    <span className="text-xs text-zinc-400">
                      相似度 {r.score.toFixed(4)}
                    </span>
                  </div>
                  <p className="text-xs text-zinc-500 mb-1">
                    {r.domain} · {new Date(r.occurred_at).toLocaleDateString("zh-CN")}
                  </p>
                  <p className="text-sm text-zinc-600 bg-zinc-50 rounded px-2 py-1 font-mono text-xs truncate">
                    {r.payload_summary}
                  </p>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
