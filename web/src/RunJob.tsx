import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { api } from './api';
import type { Run, RunJob } from './api';

// Keep the worker's job ID in this tab so a reload can resume polling without submitting a second run.
const key = 'backbone.pending-run.v1';
const active = (job?: RunJob) => !job || job.state === 'queued' || job.state === 'running';

function storedJob() {
  try { return window.sessionStorage.getItem(key); } catch { return null; }
}

function store(id: string | null) {
  try {
    if (id) window.sessionStorage.setItem(key, id);
    else window.sessionStorage.removeItem(key);
  } catch { /* The queue remains usable when storage is disabled. */ }
}

export function useRunJob(onSuccess: (run: Run) => void, onFailure: (reason: Error) => void) {
  const [id, setId] = useState(storedJob);
  const client = useQueryClient();
  const poll = useQuery({
    queryKey: ['job', id], queryFn: () => api.job(id!), enabled: Boolean(id), retry: 3, staleTime: 0,
    refetchInterval: query => active(query.state.data) && query.state.status !== 'error' ? 450 : false,
  });
  // Fetch the immutable run as soon as the worker attaches it. Keep the job ID until that fetch finishes.
  const runId = poll.data?.state === 'succeeded' ? poll.data.run_id : null;
  const result = useQuery({ queryKey: ['run', runId], queryFn: () => api.run(runId!), enabled: Boolean(runId), retry: 3 });

  useEffect(() => {
    if (!id) return;
    if (result.data) {
      store(null);
      setId(null);
      onSuccess(result.data);
    } else if (poll.data?.state === 'failed' || (poll.data?.state === 'succeeded' && !runId)) {
      store(null);
      setId(null);
      onFailure(new Error(poll.data.error ?? 'The simulation ended without a saved result.'));
    }
  }, [id, onFailure, onSuccess, poll.data, result.data, runId]);

  return {
    id,
    job: poll.data,
    error: poll.error ?? result.error,
    recover: () => { if (poll.error) void poll.refetch(); if (result.error) void result.refetch(); },
    attach: (job: RunJob) => {
      client.setQueryData(['job', job.id], job);
      store(job.id);
      setId(job.id);
    },
  };
}
