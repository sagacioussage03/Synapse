import { useEffect, useState, useCallback } from 'react';
import PageSection from '../../components/layout/PageSection';
import Button from '../../components/ui/Button';
import { cronApi } from '../../services/api';

// ── Status Dot (reuses svc-* classes) ──────────────────

function StatusDot({ status }) {
  const cls =
    status === 'running' ? 'status-dot running' :
    status === 'loading' ? 'status-dot loading' :
    'status-dot stopped';
  return <span className={cls} />;
}

// ── Cron Job Card ──────────────────────────────────────

function CronJobCard({ job, onToggle, toggling }) {
  const isToggling = toggling === job.id;

  return (
    <div
      className={`svc-card ${job.enabled ? 'svc-card--running' : ''}`}
      id={`cron-${job.id}`}
    >
      <div className="svc-card-header">
        <div className="svc-card-identity">
          <span className="svc-card-icon">⏰</span>
          <div>
            <h3 className="svc-card-name">{job.name}</h3>
            <p className="svc-card-meta">
              {job.description}
            </p>
          </div>
        </div>

        <div className="svc-card-controls">
          <div className="svc-status-label">
            <StatusDot status={isToggling ? 'loading' : job.enabled ? 'running' : 'stopped'} />
            <span className="svc-status-text">
              {isToggling ? 'Working…' : job.enabled ? 'Active' : 'Disabled'}
            </span>
          </div>
          <button
            className={`svc-toggle ${job.enabled ? 'svc-toggle--on' : ''}`}
            onClick={() => onToggle(job.id, !job.enabled)}
            disabled={isToggling}
            aria-label={`Toggle ${job.name}`}
            title={job.enabled ? 'Disable this job' : 'Enable this job'}
          >
            <span className="svc-toggle-knob" />
          </button>
        </div>
      </div>

      {/* Schedule & script details */}
      <div className="cron-details">
        <span className="cron-schedule-pill" title={job.cron_expression}>
          🕐 {job.cron_human || job.cron_expression}
        </span>
        <span className="cron-script-pill" title={`Script: ${job.script}`}>
          📄 {job.script}
        </span>
      </div>
    </div>
  );
}


// ── Main Page ──────────────────────────────────────────

export default function CronJobsPage() {
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [toggling, setToggling] = useState(null); // job id being toggled

  // Daemon state
  const [daemonRunning, setDaemonRunning] = useState(false);
  const [daemonLoading, setDaemonLoading] = useState(true);
  const [daemonToggling, setDaemonToggling] = useState(false);

  // Raw crontab viewer
  const [rawCrontab, setRawCrontab] = useState(null);
  const [rawLoading, setRawLoading] = useState(false);
  const [rawOpen, setRawOpen] = useState(false);

  // ── Fetch jobs ──────────────────────────────────────

  const fetchJobs = useCallback(async () => {
    try {
      setError(null);
      const res = await cronApi.getJobs();
      setJobs(res.data.jobs || []);
    } catch (e) {
      console.error('Failed to fetch cron jobs', e);
      setError('Could not reach Synapse backend. Is the server running?');
      setJobs([]);
    } finally {
      setLoading(false);
    }
  }, []);

  // ── Fetch daemon status ─────────────────────────────

  const fetchDaemon = useCallback(async () => {
    try {
      const res = await cronApi.getDaemon();
      setDaemonRunning(res.data.running);
    } catch (e) {
      console.error('Failed to fetch daemon status', e);
      setDaemonRunning(false);
    } finally {
      setDaemonLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchJobs();
    fetchDaemon();
  }, [fetchJobs, fetchDaemon]);

  // ── Toggle a cron job ───────────────────────────────

  const handleToggleJob = async (jobId, enabled) => {
    setToggling(jobId);
    try {
      await cronApi.toggleJob(jobId, enabled);
    } catch (e) {
      console.error('Failed to toggle cron job', e);
    }
    // Refresh after toggle
    await fetchJobs();
    setToggling(null);
  };

  // ── Toggle daemon ───────────────────────────────────

  const handleToggleDaemon = async () => {
    setDaemonToggling(true);
    try {
      await cronApi.toggleDaemon(!daemonRunning);
    } catch (e) {
      console.error('Failed to toggle crond daemon', e);
    }
    // Small delay to let the daemon start/stop
    setTimeout(async () => {
      await fetchDaemon();
      setDaemonToggling(false);
    }, 500);
  };

  // ── Fetch raw crontab ──────────────────────────────

  const handleShowRaw = async () => {
    if (rawOpen) {
      setRawOpen(false);
      return;
    }
    setRawLoading(true);
    try {
      const res = await cronApi.getRawCrontab();
      setRawCrontab(res.data.output);
    } catch (e) {
      console.error('Failed to fetch raw crontab', e);
      setRawCrontab('(error fetching crontab)');
    } finally {
      setRawLoading(false);
      setRawOpen(true);
    }
  };

  // ── Loading state ──────────────────────────────────

  if (loading) {
    return (
      <div className="app-main">
        <PageSection title="Cron Jobs" subtitle="Loading scheduled tasks…">
          <div className="empty-state">
            <span className="empty-state-icon">⏳</span>
          </div>
        </PageSection>
      </div>
    );
  }

  // ── Render ─────────────────────────────────────────

  return (
    <div className="app-main">
      {error && (
        <div className="svc-global-error">
          <span>⚠️ {error}</span>
          <Button variant="ghost" onClick={() => { fetchJobs(); fetchDaemon(); }}>Retry</Button>
        </div>
      )}

      {/* ── Daemon Control ──────────────────────────── */}
      <PageSection
        title="Cron Daemon"
        subtitle="The crond service executes scheduled tasks in the background"
      >
        <div className={`cron-daemon-bar ${daemonRunning ? 'cron-daemon-bar--on' : ''}`}>
          <div className="cron-daemon-info">
            <StatusDot status={daemonToggling || daemonLoading ? 'loading' : daemonRunning ? 'running' : 'stopped'} />
            <div>
              <span className="cron-daemon-status">
                {daemonToggling ? 'Working…' : daemonRunning ? 'crond is Running' : 'crond is Stopped'}
              </span>
              <span className="cron-daemon-hint">
                {daemonRunning
                  ? 'Scheduled tasks are being executed'
                  : 'No scheduled tasks will run until the daemon is started'}
              </span>
            </div>
          </div>
          <button
            className={`svc-toggle cron-daemon-toggle ${daemonRunning ? 'svc-toggle--on' : ''}`}
            onClick={handleToggleDaemon}
            disabled={daemonToggling || daemonLoading}
            aria-label="Toggle crond daemon"
            title={daemonRunning ? 'Stop crond' : 'Start crond'}
          >
            <span className="svc-toggle-knob" />
          </button>
        </div>
      </PageSection>

      {/* ── Job List ────────────────────────────────── */}
      <PageSection
        title="Scheduled Tasks"
        subtitle="Enable or disable individual cron jobs"
        actions={
          <Button variant="primary" onClick={fetchJobs} disabled={loading}>
            ↻ Refresh
          </Button>
        }
      >
        {jobs.length === 0 && !error ? (
          <div className="empty-state">
            <span className="empty-state-icon">📋</span>
            <h3>No cron jobs registered</h3>
            <p>Add jobs to <code>~/projects/cron-jobs/jobs.json</code> and they will appear here.</p>
          </div>
        ) : (
          <div className="svc-stack">
            {jobs.map((job) => (
              <CronJobCard
                key={job.id}
                job={job}
                onToggle={handleToggleJob}
                toggling={toggling}
              />
            ))}
          </div>
        )}
      </PageSection>

      {/* ── Raw Crontab Viewer ──────────────────────── */}
      <PageSection
        title="Verify Crontab"
        subtitle="Inspect the raw system crontab to confirm which jobs are scheduled"
        actions={
          <Button
            variant={rawOpen ? 'danger' : 'default'}
            onClick={handleShowRaw}
            disabled={rawLoading}
          >
            {rawLoading ? '⏳ Loading…' : rawOpen ? '✕ Hide' : '⌘ Show Crontab'}
          </Button>
        }
      >
        {rawOpen && (
          <pre className="cron-raw-output">
            {rawCrontab}
          </pre>
        )}
      </PageSection>
    </div>
  );
}
