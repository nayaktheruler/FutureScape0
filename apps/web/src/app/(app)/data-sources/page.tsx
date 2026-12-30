"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Database, Download, Trash2, Upload } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { Badge, Button, Card, EmptyState, LoadingState, Select } from "@/components/ui/Primitives";

export default function DataSourcesPage() {
  const qc = useQueryClient();
  const { data: projData } = useQuery({ queryKey: ["projects"], queryFn: () => apiFetch("/v1/projects") });
  const projects = projData?.projects || [];
  const { data, isLoading } = useQuery({ queryKey: ["datasets"], queryFn: () => apiFetch("/v1/datasets") });

  const [projectId, setProjectId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const uploadMut = useMutation({
    mutationFn: async () => {
      if (!file) throw new Error("Choose a CSV or XLSX file first.");
      const targetProj = projectId || projects[0]?.id;
      if (!targetProj) throw new Error("Create a decision project first.");
      const fd = new FormData();
      fd.append("file", file);
      fd.append("name", file.name);
      return apiFetch(`/v1/projects/${targetProj}/datasets`, { method: "POST", body: fd });
    },
    onSuccess: (res) => {
      setErrMsg(null);
      setFile(null);
      setStatusMsg(`Uploaded & profiled '${res.name}' (${res.row_count} rows, quality score ${res.quality.quality_score}/100).`);
      qc.invalidateQueries({ queryKey: ["datasets"] });
    },
    onError: (e: any) => setErrMsg(e.message),
  });

  const confirmMut = useMutation({
    mutationFn: (dsId: string) => apiFetch(`/v1/datasets/${dsId}/confirm`, { method: "POST", body: JSON.stringify({ column_mapping: {} }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["datasets"] }),
  });

  const delMut = useMutation({
    mutationFn: (dsId: string) => apiFetch(`/v1/datasets/${dsId}`, { method: "DELETE" }),
    onSuccess: () => {
      setStatusMsg("Dataset and private storage objects deleted.");
      qc.invalidateQueries({ queryKey: ["datasets"] });
    },
    onError: (e: any) => setErrMsg(e.message),
  });

  const handleDownload = async (dsId: string, filename: string) => {
    try {
      setErrMsg(null);
      const res = await apiFetch<any>(`/v1/datasets/${dsId}/download`, { timeoutMs: 30000 });
      if (res instanceof Blob) {
        const url = URL.createObjectURL(res);
        const a = document.createElement("a");
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
      } else if (res && typeof res === "object" && "download_url" in res) {
        window.open(res.download_url, "_blank", "noopener,noreferrer");
      }
    } catch (e: any) {
      setErrMsg(e.message);
    }
  };

  if (isLoading) return <LoadingState label="Loading data sources..." />;
  const datasets = data?.datasets || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Data Sources & Profiling</h1>
        <p className="text-sm text-[#94a3b8]">
          Upload CSV/XLSX business history. Every file is validated (MIME, magic bytes, zip-bomb & macro checks) and stored privately under random UUID keys.
        </p>
      </div>

      <Card className="p-5 space-y-3">
        <h2 className="text-sm font-semibold flex items-center gap-2"><Upload className="h-4 w-4 text-blue-400" /> Upload Dataset</h2>
        <div className="grid sm:grid-cols-4 gap-3 items-end">
          <div>
            <label className="text-[11px] text-[#64748b]">Target Project</label>
            <Select value={projectId || projects[0]?.id || ""} onChange={(e) => setProjectId(e.target.value)}>
              {projects.map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </Select>
          </div>
          <div className="sm:col-span-2">
            <label className="text-[11px] text-[#64748b]">CSV or XLSX File (max 15 MB)</label>
            <input
              type="file"
              accept=".csv,.xlsx"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="block w-full text-xs text-[#94a3b8] file:mr-3 file:rounded-md file:border file:border-[#334563] file:bg-[#1b2538] file:px-3 file:py-1.5 file:text-xs file:text-[#f1f5f9] cursor-pointer"
            />
          </div>
          <Button onClick={() => uploadMut.mutate()} disabled={!file || uploadMut.isPending || projects.length === 0}>
            {uploadMut.isPending ? "Profiling..." : "Upload & Profile"}
          </Button>
        </div>
        {statusMsg && <div className="text-xs font-mono text-emerald-300">{statusMsg}</div>}
        {errMsg && <div className="text-xs font-mono text-red-300">{errMsg}</div>}
      </Card>

      {datasets.length === 0 ? (
        <EmptyState icon={<Database className="h-6 w-6" />} title="No datasets uploaded" description="Upload anonymized sales, revenue, customer, or cost CSV/XLSX data to profile and confirm it." />
      ) : (
        <div className="space-y-4">
          {datasets.map((ds: any) => {
            const dv = ds.latest_version;
            const q = dv?.quality;
            return (
              <Card key={ds.id} className="p-5 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <h3 className="text-base font-semibold">{ds.name}</h3>
                      {ds.is_synthetic && <Badge tone="warning">Synthetic</Badge>}
                      <Badge tone={dv?.confirmed ? "success" : "warning"}>
                        {dv?.confirmed ? "Confirmed" : "Needs Review"}
                      </Badge>
                    </div>
                    <p className="text-xs text-[#64748b] font-mono mt-0.5">
                      v{dv?.version_number} • {dv?.original_filename} • {dv?.row_count} rows × {dv?.column_count} cols • SHA256: {dv?.sha256_checksum?.slice(0, 12)}...
                    </p>
                  </div>
                  <div className="flex items-center gap-3">
                    {q && (
                      <div className="text-right">
                        <div className="text-[10px] uppercase text-[#64748b]">Quality Score</div>
                        <div className={`text-xl font-mono font-bold ${q.score >= 85 ? "text-emerald-400" : q.score >= 60 ? "text-amber-400" : "text-red-400"}`}>
                          {q.score}/100
                        </div>
                      </div>
                    )}
                    {!dv?.confirmed && (
                      <Button size="sm" onClick={() => confirmMut.mutate(ds.id)}>
                        <CheckCircle2 className="h-3.5 w-3.5" /> Confirm Dataset
                      </Button>
                    )}
                    <Button variant="secondary" size="sm" onClick={() => handleDownload(ds.id, dv?.original_filename || "dataset.csv")}>
                      <Download className="h-3.5 w-3.5" /> Download
                    </Button>
                    <Button
                      variant="danger"
                      size="sm"
                      onClick={() => {
                        if (confirm(`Delete dataset "${ds.name}" and its stored files?`)) delMut.mutate(ds.id);
                      }}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </div>

                {q?.warnings?.length > 0 && (
                  <div className="space-y-1.5">
                    {q.warnings.map((w: any, i: number) => (
                      <div key={i} className="flex items-center gap-2 rounded-lg bg-amber-950/20 border border-amber-500/25 px-3 py-1.5 text-xs text-amber-200">
                        <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                        <span>[{w.code}] {w.message}</span>
                      </div>
                    ))}
                  </div>
                )}

                {dv?.preview_rows?.length > 0 && (
                  <div className="overflow-x-auto border border-[#233047] rounded-lg">
                    <table className="w-full text-xs">
                      <thead className="bg-[#0f1522] text-[#94a3b8]">
                        <tr>
                          {(dv.columns || []).map((c: any) => (
                            <th key={c.name} className="px-3 py-2 text-left font-mono font-medium whitespace-nowrap">
                              {c.name} <span className="text-[#64748b] text-[10px]">({c.inferred_type})</span>
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {dv.preview_rows.slice(0, 5).map((row: any, idx: number) => (
                          <tr key={idx} className="border-t border-[#233047]/70 font-mono">
                            {(dv.columns || []).map((c: any) => (
                              <td key={c.name} className="px-3 py-1.5 whitespace-nowrap text-[#cbd5e1]">
                                {row[c.name] === null || row[c.name] === undefined ? <span className="text-amber-400">NULL</span> : String(row[c.name])}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
